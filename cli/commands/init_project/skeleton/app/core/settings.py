from bc_fastapi.core.settings import get_settings as _get_settings
from bc_fastapi.core.settings import init_settings
from bc_fastapi.core.settings import CoreSettings


class AppSettings(CoreSettings):
	product: str = "{{PROJECT_SLUG}}"
	project_name: str = "{{PROJECT_NAME}}"
	docs_url: str | None = "/docs"


def get_settings() -> AppSettings:
	return _get_settings()  # type: ignore


init_settings(AppSettings)