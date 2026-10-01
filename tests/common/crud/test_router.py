"""common/crud/router.py (+ make/list.py, make/restore.py) — /archive/ и
/{uuid}/restore/: только явно объявленные, свои права, только при SOFT."""

from uuid import uuid4

import httpx
import pytest
from fastapi import Depends, FastAPI, Header, HTTPException

from bc_fastapi.api.di import get_db_session
from bc_fastapi.common.crud import CrudRouter
from bc_fastapi.common.crud.dto import RouteConfig
from bc_fastapi.common.crud.enums import Lookup

from ..helpers import (
	HardItemCreate,
	HardItemService,
	ItemCreate,
	ItemPublic,
	ItemUpdate,
	SoftItemService,
)
from .test_service import _create, _deleted


def need(perm: str):
	"""Право = строка в заголовке X-Perms (через запятую)."""

	def _check(x_perms: str = Header(default="")):
		if perm not in x_perms.split(","):
			raise HTTPException(403, f"missing {perm}")

	return Depends(_check)


def perms(*names: str) -> dict:
	return {"X-Perms": ",".join(names)}


ALL = perms("list", "get", "delete", "archive", "restore")


class _ItemsBase(CrudRouter):
	prefix = "/items"
	tags = ["items"]
	service_class = SoftItemService
	create_schema = ItemCreate
	update_schema = ItemUpdate
	response_schema = ItemPublic

	list_config = RouteConfig(filters={"name": [Lookup.exact]}, dependencies=[need("list")])
	get_config = RouteConfig(dependencies=[need("get")])
	delete_config = RouteConfig(dependencies=[need("delete")])


class PlainItems(_ItemsBase):
	"""Soft delete, но архив/restore НЕ объявлены."""


class ArchivedItems(_ItemsBase):
	archive_config = RouteConfig(dependencies=[need("archive")])
	restore_config = RouteConfig(dependencies=[need("restore")])


class FilteredArchiveItems(_ItemsBase):
	archive_config = RouteConfig(
		filters={"note": [Lookup.exact]}, dependencies=[need("archive")]
	)
	restore_config = RouteConfig(dependencies=[need("restore")])


def _routes(crud_router: CrudRouter) -> set[tuple[str, str]]:
	return {
		(method, route.path)
		for route in crud_router.build().routes
		for method in route.methods
	}


@pytest.fixture
async def make_client(session_factory):
	clients = []

	async def _make(crud_router: CrudRouter) -> httpx.AsyncClient:
		app = FastAPI()
		app.include_router(crud_router.build())

		async def _session():
			async with session_factory() as session:
				yield session

		app.dependency_overrides[get_db_session] = _session
		client = httpx.AsyncClient(
			transport=httpx.ASGITransport(app=app), base_url="http://test"
		)
		clients.append(client)
		return client

	yield _make
	for client in clients:
		await client.aclose()


@pytest.fixture
async def items(session):
	"""live + два удалённых (d1 с note=x, d2 с note=y)."""
	service = SoftItemService(session)
	live = await _create(service, name="live")
	d1 = await _deleted(service, name="d1", note="x")
	d2 = await _deleted(service, name="d2", note="y")
	return {"live": live.uuid, "d1": d1.uuid, "d2": d2.uuid}


# ── Регистрация маршрутов ───────────────────────────────────────────────────


class TestRegistrationAttacks:
	def test_soft_delete_alone_adds_no_archive_or_restore(self):
		routes = _routes(PlainItems())
		assert not {path for _, path in routes if "archive" in path or "restore" in path}

	def test_archive_config_on_hard_service_fails_build(self):
		class HardArchive(CrudRouter):
			prefix = "/hard"
			tags = ["hard"]
			service_class = HardItemService
			create_schema = update_schema = HardItemCreate
			response_schema = ItemPublic
			archive_config = RouteConfig()

		with pytest.raises(TypeError, match="DeleteMode.SOFT"):
			HardArchive().build()

	def test_restore_config_alone_on_hard_service_fails_build(self):
		class HardRestore(CrudRouter):
			prefix = "/hard"
			tags = ["hard"]
			service_class = HardItemService
			create_schema = update_schema = HardItemCreate
			response_schema = ItemPublic
			restore_config = RouteConfig()

		with pytest.raises(TypeError, match="DeleteMode.SOFT"):
			HardRestore().build()

	def test_disabled_configs_add_nothing(self):
		class Disabled(_ItemsBase):
			archive_config = RouteConfig(enabled=False)
			restore_config = RouteConfig(enabled=False)

		routes = _routes(Disabled())
		assert not {path for _, path in routes if "archive" in path or "restore" in path}

	def test_archive_registered_before_uuid_route(self):
		paths = [route.path for route in ArchivedItems().build().routes if "GET" in route.methods]
		assert paths.index("/items/archive/") < paths.index("/items/{uuid}/")


class TestRegistrationHappy:
	def test_declared_configs_add_routes_and_options(self):
		routes = _routes(ArchivedItems())
		assert {
			("GET", "/items/archive/"),
			("POST", "/items/{uuid}/restore/"),
			("OPTIONS", "/items/archive/"),
			("OPTIONS", "/items/{uuid}/restore/"),
		} <= routes

	def test_only_archive_declared(self):
		class OnlyArchive(_ItemsBase):
			archive_config = RouteConfig()

		paths = {path for _, path in _routes(OnlyArchive())}
		assert "/items/archive/" in paths
		assert "/items/{uuid}/restore/" not in paths


# ── Через HTTP ──────────────────────────────────────────────────────────────


class TestHttpAttacks:
	async def test_without_archive_route_archive_is_not_a_list(self, make_client, items):
		client = await make_client(PlainItems())
		r = await client.get("/items/archive/", headers=ALL)
		# Падает в /{uuid}/ и не парсится как uuid — никакого списка удалённых.
		assert r.status_code == 422

	async def test_without_restore_route_restore_is_rejected(self, make_client, items):
		client = await make_client(PlainItems())
		r = await client.post(f"/items/{items['d1']}/restore/", headers=ALL)
		assert r.status_code in (404, 405)

	async def test_list_permission_does_not_open_archive(self, make_client, items):
		client = await make_client(ArchivedItems())
		r = await client.get("/items/archive/", headers=perms("list", "get"))
		assert r.status_code == 403

	async def test_delete_permission_does_not_open_restore(self, make_client, items, session_factory):
		client = await make_client(ArchivedItems())
		r = await client.post(f"/items/{items['d1']}/restore/", headers=perms("delete"))
		assert r.status_code == 403

		async with session_factory() as other:
			assert await SoftItemService(other).get_deleted(items["d1"])  # всё ещё в архиве

	async def test_archive_permission_does_not_open_list(self, make_client, items):
		client = await make_client(ArchivedItems())
		r = await client.get("/items/", headers=perms("archive"))
		assert r.status_code == 403

	async def test_router_level_dependencies_also_guard_archive_and_restore(self, make_client, items):
		class Guarded(ArchivedItems):
			dependencies = [need("auth")]

		client = await make_client(Guarded())
		assert (await client.get("/items/archive/", headers=ALL)).status_code == 403
		assert (await client.post(f"/items/{items['d1']}/restore/", headers=ALL)).status_code == 403

	async def test_archive_does_not_leak_live(self, make_client, items):
		client = await make_client(ArchivedItems())
		r = await client.get("/items/archive/", headers=ALL)
		assert str(items["live"]) not in {i["uuid"] for i in r.json()["data"]}

	async def test_list_and_get_do_not_leak_deleted(self, make_client, items):
		client = await make_client(ArchivedItems())
		listed = await client.get("/items/", headers=ALL)
		assert [i["uuid"] for i in listed.json()["data"]] == [str(items["live"])]
		assert (await client.get(f"/items/{items['d1']}/", headers=ALL)).status_code == 404

	async def test_list_filters_are_not_inherited_by_archive(self, make_client, items):
		# У list есть фильтр name, у archive — нет: ?name= в архиве игнорируется.
		client = await make_client(ArchivedItems())
		r = await client.get("/items/archive/", params={"name": "d1"}, headers=ALL)
		assert {i["name"] for i in r.json()["data"]} == {"d1", "d2"}

	async def test_restore_live_is_404(self, make_client, items):
		client = await make_client(ArchivedItems())
		r = await client.post(f"/items/{items['live']}/restore/", headers=ALL)
		assert r.status_code == 404

	async def test_restore_unknown_is_404(self, make_client, items):
		client = await make_client(ArchivedItems())
		r = await client.post(f"/items/{uuid4()}/restore/", headers=ALL)
		assert r.status_code == 404

	async def test_restore_garbage_uuid_is_422(self, make_client, items):
		client = await make_client(ArchivedItems())
		r = await client.post("/items/not-a-uuid/restore/", headers=ALL)
		assert r.status_code == 422

	async def test_delete_twice_is_404(self, make_client, items):
		client = await make_client(ArchivedItems())
		assert (await client.delete(f"/items/{items['d1']}/", headers=ALL)).status_code == 404


class TestHttpHappy:
	async def test_archive_lists_only_deleted(self, make_client, items):
		client = await make_client(ArchivedItems())
		r = await client.get("/items/archive/", headers=perms("archive"))

		assert r.status_code == 200
		body = r.json()
		assert {i["name"] for i in body["data"]} == {"d1", "d2"}
		assert all(i["is_deleted"] for i in body["data"])
		assert body["meta"]["totalItems"] == 2

	async def test_archive_own_filters(self, make_client, items):
		client = await make_client(FilteredArchiveItems())
		r = await client.get("/items/archive/", params={"note": "y"}, headers=ALL)
		assert [i["name"] for i in r.json()["data"]] == ["d2"]

	async def test_archive_pagination(self, make_client, items):
		client = await make_client(ArchivedItems())
		r = await client.get("/items/archive/", params={"page": 2, "limit": 1}, headers=ALL)
		body = r.json()
		assert len(body["data"]) == 1
		assert body["meta"]["totalItems"] == 2

	async def test_archive_not_paginated(self, make_client, items):
		class Flat(_ItemsBase):
			archive_config = RouteConfig(paginated=False, dependencies=[need("archive")])

		client = await make_client(Flat())
		r = await client.get("/items/archive/", headers=ALL)
		assert {i["name"] for i in r.json()} == {"d1", "d2"}

	async def test_restore_round_trip(self, make_client, items):
		client = await make_client(ArchivedItems())

		r = await client.post(f"/items/{items['d1']}/restore/", headers=perms("restore"))
		assert r.status_code == 200
		assert r.json()["uuid"] == str(items["d1"])
		assert r.json()["is_deleted"] is False

		assert (await client.get(f"/items/{items['d1']}/", headers=ALL)).status_code == 200
		archive = await client.get("/items/archive/", headers=ALL)
		assert {i["name"] for i in archive.json()["data"]} == {"d2"}

	async def test_delete_then_archive(self, make_client, items):
		client = await make_client(ArchivedItems())
		assert (await client.delete(f"/items/{items['live']}/", headers=ALL)).status_code == 204

		archive = await client.get("/items/archive/", headers=ALL)
		assert {i["name"] for i in archive.json()["data"]} == {"live", "d1", "d2"}

	async def test_options_describe_archive_and_restore(self, make_client, items):
		client = await make_client(ArchivedItems())
		assert "GET" in (await client.options("/items/archive/")).json()
		assert "POST" in (await client.options(f"/items/{items['d1']}/restore/")).json()
