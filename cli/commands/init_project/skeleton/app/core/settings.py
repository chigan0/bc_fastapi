from functools import lru_cache

from bc_fastapi.core.settings import CoreSettings


class AppSettings(CoreSettings):
	product: str = "{{PROJECT_SLUG}}"
	project_name: str = "{{PROJECT_NAME}}"
	docs_url: str | None = "/docs"


@lru_cache(maxsize=1)
def get_app_settings() -> AppSettings:
	return AppSettings()
