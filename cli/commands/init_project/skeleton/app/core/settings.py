from pathlib import Path

from bc_fastapi.core.settings import get_settings as _get_settings
from bc_fastapi.core.settings import init_settings
from bc_fastapi.core.settings import CoreSettings

_version_file = Path(__file__).resolve().parents[2] / "VERSION"
_app_version = _version_file.read_text().strip() if _version_file.exists() else "0.1.0"


class AppSettings(CoreSettings):
	product: str = "{{PROJECT_SLUG}}"
	project_name: str = "{{PROJECT_NAME}}"
	version: str = _app_version
	docs_url: str | None = "/docs"


def get_settings() -> AppSettings:
	return _get_settings()  # type: ignore 


init_settings(AppSettings)