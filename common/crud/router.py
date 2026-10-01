from typing import Type, List, Any

from pydantic import BaseModel, TypeAdapter

from bc_fastapi.api.bc_api_router import BCApiRouter
from bc_fastapi.common.dto import ListResponse
from bc_fastapi.common.crud.dto import RouteConfig
from bc_fastapi.common.crud.enums import DeleteMode, ListSource
from bc_fastapi.common.crud.filters import build_filter_dependency, build_ordering_dependency
from bc_fastapi.common.crud.filterset import FilterSet, FilterField
from bc_fastapi.common.crud.scope import build_scope_dependency
from bc_fastapi.common.crud.make import (
	make_list, make_get, make_create, make_update, make_delete, make_restore,
)


def action(path: str, methods: List[str] | None = None, **kwargs):
	"""
	Decorator for custum route in CrudRouter — analogue @action from DRF.

	How use it:
		@action(path="/{uuid}/status", methods=["PATCH"], response_model=TicketPublic)
		async def change_status(self, uuid: UUID, data: StatusUpdate, ...):
			...
	"""
	def decorator(func):
		func._action_meta = {"path": path, "methods": methods or ["GET"], **kwargs}
		return func

	return decorator


class CrudRouter:
	"""
	Generator CRUD-routes. Inherit, declare class-vars, call build().

	Min example:
		class TicketRouter(CrudRouter):
			prefix          = "/tickets"
			tags            = ["Tickets"]
			service_class   = TicketService
			create_schema   = TicketCreate
			update_schema   = TicketUpdate
			response_schema = TicketPublic

		api_v1_router.include_router(TicketRouter().build())

	Route config:
		create_config = RouteConfig(
			dependencies=[Depends(require_auth)],
			pre_hook=my_pre,
			post_hook=my_post,
		)

	Route disable:
		delete_config = RouteConfig(enabled=False)

	Custum route:
		@action(path="/{uuid}/archive", methods=["PATCH"])
		async def archive(self, uuid: UUID, service: TicketService = Depends(TicketService)):
			...

	Deps on all routes:
		dependencies = [Depends(current_user)]
	"""

	prefix: str
	tags:   List[str]

	service_class:   type
	response_schema: Type[BaseModel]
	list_schema:     Type[BaseModel] | None = None
	create_schema:   Type[BaseModel]
	update_schema:   Type[BaseModel]

	# None = используется дефолтный RouteConfig()
	list_config:   RouteConfig | None = None
	get_config:    RouteConfig | None = None
	create_config: RouteConfig | None = None
	update_config: RouteConfig | None = None
	delete_config: RouteConfig | None = None
	# Архив (GET /archive/) и восстановление (POST /{uuid}/restore/) — только
	# если объявлены явно; None — ручек нет. Ничего не наследуют от list/delete:
	# права, фильтры, сортировка, scope — из своего конфига. Требуют
	# DeleteMode.SOFT у сервиса, иначе TypeError в build().
	archive_config: RouteConfig | None = None
	restore_config: RouteConfig | None = None

	# Зависимости на весь роутер (RBAC/JWT позже)
	# Не менять напрямую через CrudRouter.dependencies — объявляй в наследнике
	dependencies: List[Any] = []

	def __init_subclass__(cls, **kwargs):
		super().__init_subclass__(**kwargs)
		
		# Каждый наследник получает свою копию списка зависимостей

		if "dependencies" not in cls.__dict__:
			setattr(cls, "dependencies", [])

	def _cfg(self, attr: str) -> RouteConfig:
		return getattr(self, attr, None) or RouteConfig()

	def _list_deps(self, list_cfg: RouteConfig) -> tuple:
		"""(filter_dep, ordering_dep, scope_dep) из конфига списка или архива."""
		model = self.service_class.model

		filter_dep = None
		if list_cfg.filter_class:
			filter_dep = list_cfg.filter_class.as_dependency(model)
		elif list_cfg.filters:
			filter_dep = build_filter_dependency(model, list_cfg.filters)

		ordering_dep = None
		if list_cfg.ordering:
			ordering_dep = build_ordering_dependency(
				model, list_cfg.ordering, list_cfg.default_ordering,
			)

		scope_dep = None
		if list_cfg.owner_field and list_cfg.scope_permission:
			scope_dep = build_scope_dependency(model, list_cfg)

		return filter_dep, ordering_dep, scope_dep

	def _collect_actions(self):
		actions = []
		for attr_name in dir(self.__class__):
			method = getattr(self.__class__, attr_name, None)
			if callable(method) and hasattr(method, "_action_meta"):
				actions.append((attr_name, method._action_meta.copy()))
		return actions

	def build(self) -> BCApiRouter:
		resource = self.prefix.strip("/").replace("/", "_")
		router   = BCApiRouter(
			prefix=self.prefix,
			tags=self.tags,
			dependencies=self.dependencies
		)

		list_cfg   = self._cfg("list_config")
		get_cfg    = self._cfg("get_config")
		create_cfg = self._cfg("create_config")
		update_cfg = self._cfg("update_config")
		delete_cfg = self._cfg("delete_config")

		# @action регистрируем ДО параметризованных путей (/{uuid}),
		# иначе FastAPI перехватит /schema как /{uuid}
		for attr_name, meta in self._collect_actions():
			path    = meta.pop("path")
			methods = meta.pop("methods")
			router.add_api_route(path, getattr(self, attr_name), methods=methods, **meta)

		filter_dep, ordering_dep, list_scope_dep = self._list_deps(list_cfg)
		_list_schema = self.list_schema or self.response_schema
		_response_model = (
			list[_list_schema] if not list_cfg.paginated
			else ListResponse[_list_schema]
		)

		# Архив/restore — только явно объявленные и только при DeleteMode.SOFT.
		archive_cfg = self.archive_config
		restore_cfg = self.restore_config
		if (archive_cfg or restore_cfg) and self.service_class.delete_mode is not DeleteMode.SOFT:
			raise TypeError(
				f"{type(self).__name__}: archive_config/restore_config require "
				f"{self.service_class.__name__}.delete_mode = DeleteMode.SOFT"
			)
		archive_enabled = archive_cfg is not None and archive_cfg.enabled
		restore_enabled = restore_cfg is not None and restore_cfg.enabled

		# /archive/ — ДО /{uuid}/, иначе GET /{uuid}/ перехватит "archive".
		if archive_enabled:
			archive_filter_dep, archive_ordering_dep, archive_scope_dep = self._list_deps(archive_cfg)
			archive_response_model = (
				list[_list_schema] if not archive_cfg.paginated
				else ListResponse[_list_schema]
			)
			router.add_api_route(
				"/archive/",
				make_list(
					self.service_class,
					_list_schema,
					filter_dep=archive_filter_dep,
					ordering_dep=archive_ordering_dep,
					scope_dep=archive_scope_dep,
					enrich_dep=archive_cfg.list_enrich,
					page_size=archive_cfg.page_size,
					max_page_size=archive_cfg.max_page_size,
					paginated=archive_cfg.paginated,
					source=ListSource.ARCHIVE,
				),
				methods=["GET"],
				response_model=archive_response_model,
				dependencies=archive_cfg.dependencies,
				name=f"{resource}_archive",
				summary=archive_cfg.summary,
			)

		if list_cfg.enabled:
			router.add_api_route(
				"/",
				make_list(
					self.service_class,
					_list_schema,
					filter_dep=filter_dep,
					ordering_dep=ordering_dep,
					scope_dep=list_scope_dep,
					enrich_dep=list_cfg.list_enrich,
					page_size=list_cfg.page_size,
					max_page_size=list_cfg.max_page_size,
					paginated=list_cfg.paginated,
				),
				methods=["GET"],
				response_model=_response_model,
				dependencies=list_cfg.dependencies,
				name=f"{resource}_list",
				summary=list_cfg.summary,
			)

		if get_cfg.enabled:
			model = self.service_class.model

			get_scope_dep = None
			if get_cfg.owner_field and get_cfg.scope_permission:
				get_scope_dep = build_scope_dependency(model, get_cfg)

			router.add_api_route(
				"/{uuid}/",
				make_get(self.service_class, self.response_schema, scope_dep=get_scope_dep, enrich_dep=get_cfg.get_enrich),
				methods=["GET"],
				response_model=self.response_schema,
				dependencies=get_cfg.dependencies,
				name=f"{resource}_get",
				summary=get_cfg.summary,
			)

		if create_cfg.enabled:
			router.add_api_route(
				"/",
				make_create(self.service_class, self.create_schema, self.response_schema, create_cfg),
				methods=["POST"],
				response_model=self.response_schema,
				status_code=201,
				dependencies=create_cfg.dependencies,
				name=f"{resource}_create",
				summary=create_cfg.summary,
			)

		if update_cfg.enabled:
			router.add_api_route(
				"/{uuid}/",
				make_update(self.service_class, self.update_schema, self.response_schema, update_cfg),
				methods=["PATCH"],
				response_model=self.response_schema,
				dependencies=update_cfg.dependencies,
				name=f"{resource}_update",
				summary=update_cfg.summary,
			)

		if delete_cfg.enabled:
			router.add_api_route(
				"/{uuid}/",
				make_delete(self.service_class, delete_cfg),
				methods=["DELETE"],
				status_code=204,
				dependencies=delete_cfg.dependencies,
				name=f"{resource}_delete",
				summary=delete_cfg.summary,
			)

		if restore_enabled:
			router.add_api_route(
				"/{uuid}/restore/",
				make_restore(self.service_class, self.response_schema),
				methods=["POST"],
				response_model=self.response_schema,
				dependencies=restore_cfg.dependencies,
				name=f"{resource}_restore",
				summary=restore_cfg.summary,
			)

		if list_cfg.enabled:
			_list_options: dict = {"response": TypeAdapter(ListResponse[_list_schema]).json_schema()}

			if list_cfg.filter_class:
				_list_options["filters"] = list_cfg.filter_class.options_schema()
			elif list_cfg.filters:
				_list_options["filters"] = {
					k: {"lookups": [l.value for l in v]}
					for k, v in list_cfg.filters.items()
				}

			if list_cfg.ordering:
				_list_options["ordering"] = {
					"allowed": list_cfg.ordering,
					"default": list_cfg.default_ordering,
				}

			router._register_options("/", "GET", _list_options)
		if create_cfg.enabled:
			router._register_options("/", "POST", {
				"request":  self.create_schema.model_json_schema(),
				"response": self.response_schema.model_json_schema(),
			})
		if get_cfg.enabled:
			router._register_options("/{uuid}/", "GET", {
				"response": self.response_schema.model_json_schema(),
			})
		if update_cfg.enabled:
			router._register_options("/{uuid}/", "PATCH", {
				"request":  self.update_schema.model_json_schema(),
				"response": self.response_schema.model_json_schema(),
			})
		if delete_cfg.enabled:
			router._register_options("/{uuid}/", "DELETE", {})
		if archive_enabled:
			router._register_options("/archive/", "GET", {
				"response": TypeAdapter(ListResponse[_list_schema]).json_schema(),
			})
		if restore_enabled:
			router._register_options("/{uuid}/restore/", "POST", {
				"response": self.response_schema.model_json_schema(),
			})

		return router
