from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any
from uuid import UUID
from weakref import WeakSet


class _EnrichRegistry:
	def __init__(self):
		self.objects: WeakSet = WeakSet()
		self.cache: dict[UUID, Any] = {}


class BaseEnrichable:
	"""
	Level 2 base. Subclass to define a concrete enrichment type.

	Each subclass must define:
	  - _fields_attr: str — name of the dict attribute on model (e.g. "_user_fields")
	  - _get_registry() — returns the ContextVar for this type
	  - _fetch_bulk()   — bulk fetch from external source

	Usage:
		_my_registry: ContextVar = ContextVar("_my_enrich", default=None)

		class MyEnrichable(BaseEnrichable):
			_fields_attr = "_my_fields"

			@classmethod
			def _get_registry(cls) -> ContextVar:
				return _my_registry

			@classmethod
			async def _fetch_bulk(cls, service, uuids: list[UUID]) -> dict[UUID, Any]:
				return await service.my_client.get_bulk(uuids)

		event.listen(MyEnrichable, "load", MyEnrichable._on_load, propagate=True)
		event.listen(MyEnrichable, "refresh", MyEnrichable._on_load, propagate=True)

	On the model:
		class Invoice(Base, MyEnrichable, OtherEnrichable):
			_my_fields    = {"owner_uuid": "owner"}
			_other_fields = {"org_uuid": "org"}
	"""

	_fields_attr: str = "_enrich_fields"
	_enrich_types: list[type[BaseEnrichable]] = []

	def __init_subclass__(cls, **kwargs: Any) -> None:
		super().__init_subclass__(**kwargs)
		if "_fetch_bulk" in cls.__dict__:
			BaseEnrichable._enrich_types.append(cls)

	@classmethod
	def _get_registry(cls) -> ContextVar:
		raise NotImplementedError

	@classmethod
	async def _fetch_bulk(cls, service: Any, uuids: list[UUID]) -> dict[UUID, Any]:
		raise NotImplementedError

	@classmethod
	def _on_load(cls, target: Any, *_: Any) -> None:
		reg = cls._get_registry().get()
		if reg is not None:
			reg.objects.add(target)


class EnrichServiceMixin:
	"""
	Service mixin. Add to any service that needs enrichment.

	Usage:
		class TicketService(BaseService, EnrichServiceMixin):
			async def get_list(self):
				tickets = await self.repo.find_all()
				await self.enrich()
				return tickets
	"""

	@contextmanager
	def enrich_context(self):
		tokens = []
		for enrich_type in BaseEnrichable._enrich_types:
			token = enrich_type._get_registry().set(_EnrichRegistry())
			tokens.append((enrich_type, token))
		try:
			yield
		finally:
			for enrich_type, token in tokens:
				enrich_type._get_registry().reset(token)

	async def enrich(self) -> None:
		for enrich_type in BaseEnrichable._enrich_types:
			reg = enrich_type._get_registry().get()
			if reg is None:
				continue

			fields_attr = enrich_type._fields_attr
			new_uuids: set[UUID] = set()
			for obj in reg.objects:
				fields: dict[str, str] = getattr(obj, fields_attr, {})
				for field in fields:
					uuid = getattr(obj, field, None)
					if uuid and uuid not in reg.cache:
						new_uuids.add(uuid)

			if new_uuids:
				fetched = await enrich_type._fetch_bulk(self, list(new_uuids))
				reg.cache.update(fetched)

			for obj in reg.objects:
				fields = getattr(obj, fields_attr, {})
				for field, attr in fields.items():
					uuid = getattr(obj, field, None)
					setattr(obj, attr, reg.cache.get(uuid) if uuid else None)
