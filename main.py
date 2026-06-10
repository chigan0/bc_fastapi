from datetime import datetime, UTC
from typing import Awaitable, Optional, AsyncContextManager, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from bc_fastapi.api.router import g_init_router
from bc_fastapi.core.settings import CoreSettings, init_settings, get_settings
from bc_fastapi.core.lifespan import lifespan, set_extra_lifespan
from bc_fastapi.core.database.all_models import load_all_models
from bc_fastapi.core.database import check_database_connection
from bc_fastapi.core.context import set_request_base_url, set_client_timezone
from bc_fastapi.core.client_ip import set_client_ip
from bc_fastapi.infrastructure.redis import get_redis
from bc_fastapi.core.health import HealthCheckError


def init_core_bc(
	settings: CoreSettings,
	*,
	g_router_prefix: Optional[str] = None,
	extra_lifespan: Optional[Callable[[FastAPI], AsyncContextManager]] = None,
	extra_health_check: Optional[Callable[[], Awaitable[dict | None]]] = None,
):
	# Регистрируем настройки проекта
	init_settings(type(settings))

	# Регистрируем дополнительный lifespan проекта
	if extra_lifespan:
		set_extra_lifespan(extra_lifespan)

	# Загружаем все модели (bc_fastapi + app)
	load_all_models()

	settings = get_settings()

	app = FastAPI(
		title=settings.project_name,
		version=settings.version,
		lifespan=lifespan,
		docs_url=settings.docs_url,
		redoc_url=None,
	)

	@app.middleware("http")
	async def request_context_middleware(request: Request, call_next):
		set_request_base_url(str(request.base_url).rstrip("/"))
		set_client_ip(request)
		set_client_timezone(request.headers.get("X-Timezone"))
		return await call_next(request)

	# --- Global Middleware ---
	app.add_middleware(
		CORSMiddleware,
		allow_origin_regex=settings.cors.allow_origin_regex,
		allow_origins=settings.cors.allow_origins,
		allow_credentials=settings.cors.allow_credentials,
		allow_methods=settings.cors.allow_methods,
		allow_headers=settings.cors.allow_headers,
		max_age=settings.cors.max_age,
	)

	# --- Root route ---
	@app.get("/", tags=["Root"])
	async def read_root():
		return {"message": f"Welcome to {settings.project_name}"}
	

	@app.get("/health/live", tags=["Root", "Health"])
	async def health_live():
		return {
			"timestamp": datetime.now(UTC).isoformat(),
		}

	@app.get("/health/ready", tags=["Root", "Health"])
	async def health_ready(response: Response):
		checks = {}
		details = {}

		if settings.db:
			db_ok = await check_database_connection(auto_raise=False)
			checks["database"] = "ok" if db_ok else "error"

		if settings.bc_redis:
			try:
				await get_redis().ping()
				checks["redis"] = "ok"
			except Exception:
				checks["redis"] = "error"

		if extra_health_check:
			try:
				result = await extra_health_check()
				if result:
					checks.update(result)
			except HealthCheckError as e:
				checks[e.name] = "error"
				details[e.name] = {"message": str(e), **e.data}
			except Exception as e:
				checks["app"] = "error"
				details["app"] = {"message": str(e)}

		healthy = all(v == "ok" for v in checks.values())
		if not healthy:
			response.status_code = 503

		resp = {
			"status": "ok" if healthy else "degraded",
			"lib": "BC",
			"lib_version": settings.bc_version,
			"project": settings.project_name,
			"version": settings.version,
			"checks": checks,
			"timestamp": datetime.now(UTC).isoformat(),
		}
		if details:
			resp["details"] = details
		return resp



	settings.media_path.mkdir(parents=True, exist_ok=True)
	app.mount(
		settings.media_url,
		StaticFiles(directory=str(settings.media_path)),
		name="media"
	)

	g_router = g_init_router(g_router_prefix)
	app.include_router(g_router)

	return app
