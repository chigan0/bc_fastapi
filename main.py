from pathlib import Path
from typing import Optional, AsyncContextManager, Callable

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from bc_fastapi.api.router import g_init_router
from bc_fastapi.core.settings import CoreSettings, init_settings
from bc_fastapi.core.lifespan import lifespan, set_extra_lifespan
from bc_fastapi.core.database.all_models import load_all_models
from bc_fastapi.utils.module_loader import register_modules_path


def init_core_bc(
	settings: CoreSettings,
	*,
	modules_path: str | Path | None = None,
	modules_prefix: str | None = None,
	g_router_prefix: Optional[str] = None,
	extra_lifespan: Optional[Callable[[FastAPI], AsyncContextManager]] = None,
):
	# Регистрируем настройки проекта
	init_settings(type(settings))

	# Регистрируем модули проекта
	if modules_path and modules_prefix:
		register_modules_path(Path(modules_path), modules_prefix)

	# Регистрируем дополнительный lifespan проекта
	if extra_lifespan:
		set_extra_lifespan(extra_lifespan)

	# Загружаем все модели (bc_fastapi + app)
	load_all_models()

	app = FastAPI(
		title=settings.project_name,
		version=settings.version,
		lifespan=lifespan,
		docs_url=settings.docs_url,
		redoc_url=None,
	)

	# --- Global Middleware ---
	app.add_middleware(
		CORSMiddleware,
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

	settings.media_path.mkdir(parents=True, exist_ok=True)
	app.mount(
		settings.media_url,
		StaticFiles(directory=str(settings.media_path)),
		name="media"
	)

	g_router = g_init_router(g_router_prefix)
	app.include_router(g_router)

	return app
