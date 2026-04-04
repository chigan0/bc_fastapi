import uvicorn

from bc_fastapi.core.settings import get_settings


def run_server(app_path: str = "app.main:app"):
	settings = get_settings()

	uvicorn.run(
		app_path,
		host=settings.host,
		port=settings.port,
		reload=settings.debug,
		timeout_keep_alive=settings.timeout_keep_alive,
	)
