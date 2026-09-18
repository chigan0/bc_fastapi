import pytest
from fastapi import Depends
from pydantic import BaseModel

from bc_fastapi.api.bc_api_router import BCApiRouter, _detect_body, _build_method_schema
from bc_fastapi.common.rate_limit import StatusBlockConfig
from bc_fastapi.common.rate_limit.status_block import StatusBlockRoute


class _DummyModel(BaseModel):
	"""Единственная тестовая BaseModel — тестам важна не форма схемы, а факт её наличия."""

	value: str


class _FakeFilterClass:
	@staticmethod
	def options_schema():
		return {"fields": ["name"]}


def _dep_provider():
	return "fake-service"


def _endpoint_no_args():
	return {"ok": True}


def _route(routes, path: str, method: str):
	return next(
		(
			r
			for r in routes
			if getattr(r, "path", None) == path
			and method in getattr(r, "methods", set())
		),
		None,
	)


class TestDetectBody:
	def test_finds_basemodel_param(self):
		def endpoint(data: _DummyModel): ...

		assert _detect_body(endpoint) is _DummyModel

	def test_skips_depends_param_even_if_basemodel_annotated(self):
		# Так себя ведёт реальный код: Depends-параметры пропускаются ДО проверки
		# аннотации, поэтому даже BaseModel-параметр с Depends() не считается телом.
		def endpoint(data: _DummyModel = Depends(lambda: _DummyModel(value="x"))): ...

		assert _detect_body(endpoint) is None

	def test_ignores_non_basemodel_params(self):
		def endpoint(user_uuid: str, limit: int = 10): ...

		assert _detect_body(endpoint) is None

	def test_finds_basemodel_among_other_params(self):
		def endpoint(
			user_uuid: str, data: _DummyModel, service=Depends(_dep_provider)
		): ...

		assert _detect_body(endpoint) is _DummyModel

	def test_no_params_returns_none(self):
		def endpoint(): ...

		assert _detect_body(endpoint) is None

	def test_unresolvable_annotation_returns_none(self):
		# get_type_hints() пытается резолвить строковую аннотацию как имя в globals —
		# несуществующее имя роняет её с NameError, что должно тихо дать None.
		def endpoint(data: "_TotallyUndefinedTypeName"): ...

		assert _detect_body(endpoint) is None

	def test_unannotated_param_is_skipped_not_fatal(self):
		# У параметра без аннотации нет записи в get_type_hints() — код должен
		# просто пропустить его и продолжить искать среди остальных параметров.
		def endpoint(raw, data: _DummyModel): ...

		assert _detect_body(endpoint) is _DummyModel


class TestBuildMethodSchema:
	def test_empty_when_nothing_provided(self):
		def endpoint(): ...

		assert _build_method_schema(endpoint) == {}

	def test_includes_request_when_body_detected(self):
		def endpoint(data: _DummyModel): ...

		schema = _build_method_schema(endpoint)
		assert schema["request"] == _DummyModel.model_json_schema()
		assert set(schema.keys()) == {"request"}

	def test_includes_query(self):
		def endpoint(): ...

		schema = _build_method_schema(endpoint, query=_DummyModel)
		assert schema["query"] == _DummyModel.model_json_schema()

	def test_includes_headers(self):
		def endpoint(): ...

		schema = _build_method_schema(endpoint, headers=_DummyModel)
		assert schema["headers"] == _DummyModel.model_json_schema()

	def test_includes_filters(self):
		def endpoint(): ...

		schema = _build_method_schema(endpoint, filter_class=_FakeFilterClass)
		assert schema["filters"] == {"fields": ["name"]}

	def test_includes_response(self):
		def endpoint(): ...

		schema = _build_method_schema(endpoint, response_model=_DummyModel)
		assert schema["response"] == _DummyModel.model_json_schema()

	def test_response_schema_failure_is_swallowed(self):
		def endpoint(): ...

		# object() — не валидируемый TypeAdapter тип, должен тихо пропуститься,
		# а не уронить весь _build_method_schema.
		schema = _build_method_schema(endpoint, response_model=object())
		assert "response" not in schema

	def test_all_pieces_combined(self):
		def endpoint(data: _DummyModel): ...

		schema = _build_method_schema(
			endpoint,
			response_model=_DummyModel,
			query=_DummyModel,
			headers=_DummyModel,
			filter_class=_FakeFilterClass,
		)
		assert set(schema.keys()) == {
			"request",
			"query",
			"headers",
			"filters",
			"response",
		}


class TestRegisterOptions:
	def test_empty_schema_is_not_registered(self):
		router = BCApiRouter()
		router._register_options("/x", "get", {})

		assert router._schema_map == {}
		assert _route(router.routes, "/x", "OPTIONS") is None

	def test_second_method_on_same_path_does_not_duplicate_options_route(self):
		router = BCApiRouter()
		router.get("/{id}", response_model=_DummyModel)(_endpoint_no_args)
		router.post("/{id}", response_model=_DummyModel)(_endpoint_no_args)

		options_routes = [
			r for r in router.routes if r.path == "/{id}" and "OPTIONS" in r.methods
		]
		assert len(options_routes) == 1
		assert set(router._schema_map["/{id}"].keys()) == {"GET", "POST"}

	async def test_options_handler_returns_current_schema_map_entry(self):
		router = BCApiRouter()
		router.get("/{id}", response_model=_DummyModel)(_endpoint_no_args)

		options_route = _route(router.routes, "/{id}", "OPTIONS")
		result = await options_route.endpoint()
		assert result == router._schema_map["/{id}"]


class TestWrapMethods:
	def test_put_registers_route(self):
		router = BCApiRouter()
		router.put("/{id}", response_model=_DummyModel)(_endpoint_no_args)
		assert _route(router.routes, "/{id}", "PUT") is not None

	def test_patch_registers_route(self):
		router = BCApiRouter()
		router.patch("/{id}", response_model=_DummyModel)(_endpoint_no_args)
		assert _route(router.routes, "/{id}", "PATCH") is not None

	def test_status_blocks_kwarg_overrides_route_class(self):
		router = BCApiRouter()
		router.post(
			"/login",
			response_model=_DummyModel,
			status_blocks=[StatusBlockConfig(status=401, times=3, block_seconds=60)],
		)(_endpoint_no_args)

		route = _route(router.routes, "/login", "POST")
		assert isinstance(route, StatusBlockRoute)

	def test_without_status_blocks_route_is_plain(self):
		router = BCApiRouter()
		router.post("/login", response_model=_DummyModel)(_endpoint_no_args)

		route = _route(router.routes, "/login", "POST")
		assert not isinstance(route, StatusBlockRoute)
