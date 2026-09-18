import warnings

import pytest
from fastapi import APIRouter
from pydantic import BaseModel

from bc_fastapi.api.bc_router import BCRouter
from bc_fastapi.api.bc_api_router import BCApiRouter

# reset_bc_router_registry (autouse) — в tests/api/conftest.py


class _DummyModel(BaseModel):
	value: str


class _ConflictBody(BaseModel):
	value: str


def _dummy_endpoint(data: _DummyModel):
	# Тело обязательно: у BCApiRouter пустая схема (_build_method_schema() == {})
	# значит _register_options вообще не создаёт OPTIONS-роут (if not schema: return).
	# Без непустой схемы весь merge/dedup-механизм под тестом не сработает ни разу.
	return {"ok": True}


def _route_count(routes, path: str, method: str) -> int:
	return sum(
		1
		for r in routes
		if getattr(r, "path", None) == path and method in getattr(r, "methods", set())
	)


def _has_route(routes, path: str, method: str) -> bool:
	return _route_count(routes, path, method) > 0


class TestNonBCApiRouterBypass:
	def test_plain_api_router_is_not_tracked_as_primary(self):
		bc_router = BCRouter()
		plain = APIRouter()
		plain.get("/health")(_dummy_endpoint)

		bc_router.include_router(plain)

		assert bc_router._primary_api_routers == {}
		assert _has_route(bc_router.routes, "/health", "GET")


class TestFirstInclusionBecomesPrimary:
	def test_becomes_primary_and_its_routes_are_registered(self):
		bc_router = BCRouter()
		router_a = BCApiRouter()
		router_a.get("/{id}")(_dummy_endpoint)

		bc_router.include_router(router_a)

		assert bc_router._primary_api_routers[""] is router_a
		assert _has_route(bc_router.routes, "/{id}", "GET")
		assert _has_route(bc_router.routes, "/{id}", "OPTIONS")


class TestDisjointPathsAreNotMerged:
	def test_second_router_different_path_stays_independent(self):
		bc_router = BCRouter()
		router_a = BCApiRouter()
		router_b = BCApiRouter()
		router_a.get("/{id}")(_dummy_endpoint)
		router_b.get("/list")(_dummy_endpoint)

		bc_router.include_router(router_a)
		bc_router.include_router(router_b)

		primary = bc_router._primary_api_routers[""]
		assert primary is router_a
		assert "/list" not in primary._schema_map  # схема НЕ перетекла в primary

		# но собственный OPTIONS router_b всё равно зарегистрирован как есть
		assert _route_count(bc_router.routes, "/list", "OPTIONS") == 1


class TestOverlappingPathDifferentMethods:
	def test_merges_schema_and_dedupes_options_route(self):
		bc_router = BCRouter()
		router_a = BCApiRouter()
		router_b = BCApiRouter()
		router_a.get("/{id}")(_dummy_endpoint)
		router_b.post("/{id}")(_dummy_endpoint)

		bc_router.include_router(router_a)

		with warnings.catch_warnings():
			warnings.simplefilter(
				"error"
			)  # разных методов на одном пути — конфликта быть не должно
			bc_router.include_router(router_b)

		primary = bc_router._primary_api_routers[""]
		assert set(primary._schema_map["/{id}"].keys()) == {"GET", "POST"}

		assert (
			_route_count(bc_router.routes, "/{id}", "OPTIONS") == 1
		)  # не задублировался
		assert _has_route(bc_router.routes, "/{id}", "GET")
		assert _has_route(bc_router.routes, "/{id}", "POST")


class TestConflictWarnsAndOverwrites:
	def test_same_path_and_method_warns_and_second_schema_wins(self):
		bc_router = BCRouter()
		router_a = BCApiRouter()
		router_b = BCApiRouter()

		router_a.get("/{id}")(_dummy_endpoint)  # схема без "request"

		def get_item_with_body(data: _ConflictBody): ...

		router_b.get("/{id}")(get_item_with_body)  # схема с "request" — заведомо другая

		bc_router.include_router(router_a)

		with pytest.warns(UserWarning, match="OPTIONS schema conflict"):
			bc_router.include_router(router_b)

		primary = bc_router._primary_api_routers[""]
		assert primary._schema_map["/{id}"]["GET"] == {
			"request": _ConflictBody.model_json_schema()
		}


class TestPartialPathOverlap:
	def test_only_colliding_path_is_deduped(self):
		bc_router = BCRouter()
		router_a = BCApiRouter()
		router_b = BCApiRouter()

		router_a.get("/{id}")(_dummy_endpoint)
		router_b.post("/{id}")(_dummy_endpoint)  # коллизия по пути с router_a
		router_b.get("/other")(_dummy_endpoint)  # путь, которого у router_a нет

		bc_router.include_router(router_a)
		bc_router.include_router(router_b)

		primary = bc_router._primary_api_routers[""]
		assert set(primary._schema_map["/{id}"].keys()) == {"GET", "POST"}
		assert "/other" not in primary._schema_map

		assert _route_count(bc_router.routes, "/{id}", "OPTIONS") == 1
		assert _route_count(bc_router.routes, "/other", "OPTIONS") == 1


class TestChainedMerges:
	def test_third_router_merges_into_same_original_primary(self):
		bc_router = BCRouter()
		router_a = BCApiRouter()
		router_b = BCApiRouter()
		router_c = BCApiRouter()

		router_a.get("/{id}")(_dummy_endpoint)
		router_b.post("/{id}")(_dummy_endpoint)
		router_c.delete("/{id}")(_dummy_endpoint)

		bc_router.include_router(router_a)
		bc_router.include_router(router_b)
		bc_router.include_router(router_c)

		primary = bc_router._primary_api_routers[""]
		assert primary is router_a  # primary не подменился на второй/третий
		assert set(primary._schema_map["/{id}"].keys()) == {"GET", "POST", "DELETE"}
		assert _route_count(bc_router.routes, "/{id}", "OPTIONS") == 1
