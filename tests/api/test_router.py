from fastapi import APIRouter

import bc_fastapi.api.router as router_module
from bc_fastapi.api.router import g_init_router


class TestGInitRouter:
	def test_no_prefix_defaults_to_empty(self, monkeypatch):
		monkeypatch.setattr(router_module, "autodiscover_routers", lambda: [])
		router = g_init_router()
		assert router.prefix == ""

	def test_custom_prefix_is_applied(self, monkeypatch):
		monkeypatch.setattr(router_module, "autodiscover_routers", lambda: [])
		router = g_init_router(prefix="/api")
		assert router.prefix == "/api"

	def test_includes_all_discovered_routers(self, monkeypatch):
		sub_a = APIRouter()
		sub_a.get("/a")(lambda: {"ok": True})
		sub_b = APIRouter()
		sub_b.get("/b")(lambda: {"ok": True})

		monkeypatch.setattr(
			router_module, "autodiscover_routers", lambda: [sub_a, sub_b]
		)

		router = g_init_router()
		paths = {r.path for r in router.routes}
		assert {"/a", "/b"} <= paths
