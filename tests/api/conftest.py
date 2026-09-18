from contextlib import AsyncExitStack

import pytest
from starlette.requests import Request

import bc_fastapi.api.bc_router as bc_router_module


@pytest.fixture(autouse=True)
def reset_bc_router_registry():
	"""Изолирует глобальный BCRouter._REGISTRY между тестами этого пакета —
	autouse, чтобы каждый новый файл в tests/api/ получал это бесплатно."""
	snapshot = list(bc_router_module._REGISTRY)
	yield
	bc_router_module._REGISTRY.clear()
	bc_router_module._REGISTRY.extend(snapshot)


@pytest.fixture
def make_request():
	"""Фабрика минимального Starlette Request без поднятия сервера/TestClient —
	для тестов FastAPI DI-зависимостей (напр. dep_or)."""

	def _make(
		headers: dict[str, str] | None = None, method: str = "GET", path: str = "/"
	) -> Request:
		raw_headers = [
			(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()
		]
		scope = {
			"type": "http",
			"method": method,
			"path": path,
			"raw_path": path.encode(),
			"query_string": b"",
			"headers": raw_headers,
			"client": ("test", 123),
			"server": ("test", 80),
			# FastAPI's solve_dependencies() требует готовые AsyncExitStack'и в scope —
			# в реальном приложении их кладёт сам FastAPI при обработке запроса.
			"fastapi_inner_astack": AsyncExitStack(),
			"fastapi_function_astack": AsyncExitStack(),
		}
		return Request(scope)

	return _make
