import warnings
from pathlib import Path
from datetime import timedelta
from functools import lru_cache
from typing import Optional, Callable
from zoneinfo import ZoneInfo

from pydantic import BaseModel, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LIB_DIR = Path(__file__).resolve().parent.parent
BASE_DIR = LIB_DIR.parent

_LIB_VERSION_FILE = LIB_DIR / "VERSION"
_LIB_VERSION = _LIB_VERSION_FILE.read_text().strip() if _LIB_VERSION_FILE.exists() else "0.0.0"

class DatabaseConfig(BaseModel):
	host: str
	port: int = 5432
	user: str
	password: SecretStr  # Защитит пароль от случайного вывода в логи
	name: str
	driver: str = "postgresql+asyncpg"
	echo: bool = False

	@property
	def url(self) -> str:
		# get_secret_value() нужен для распаковки SecretStr
		return f"{self.driver}://{self.user}:{self.password.get_secret_value()}@{self.host}:{self.port}/{self.name}"


class OAuthConfig(BaseModel):
	public_key: Optional[SecretStr] = None
	private_key: Optional[SecretStr] = None
	jwks_url: Optional[str] = None
	access_expire: timedelta = timedelta(minutes=15)
	refresh_expire: timedelta = timedelta(days=7)

	@model_validator(mode="after")
	def check_key_source(self) -> "OAuthConfig":
		if not self.public_key and not self.jwks_url:
			raise ValueError("Either OAUTH__PUBLIC_KEY or OAUTH__JWKS_URL must be set")
		return self


class PermissionsConfig(BaseModel):
	# Проекту-потребителю нужно явно включить wildcard ("module:*" матчит любой
	# "module:action") — по умолчанию выключено, т.к. bc_fastapi используют и
	# другие проекты, для которых это может быть нежелательным поведением.
	wildcard_enabled: bool = False


class CookieConfig(BaseModel):
	secure: bool = False
	samesite: str = "lax"
	domain: str | None = None
	path: str = "/"
	httponly: bool = True


class CORSConfig(BaseModel):
	allow_origins: list[str] = ["http://127.0.0.1:5173", "http://127.0.0.1:5174"]
	allow_credentials: bool = True
	allow_methods: list[str] = ["*"]
	allow_headers: list[str] = ["*"]
	max_age: int = 1800
	allow_origin_regex: str | None = r"https?://.*\.oks\.group"


class RedisConfig(BaseModel):
	url: str = "redis://localhost:6379/0"
	blocking: bool = True
	max_connections: int = 20
	timeout: float = 5.0
	socket_connect_timeout: float = 5.0
	socket_timeout: float = 5.0
	retry_on_timeout: bool = True
	health_check_interval: int = 30

	def connection_kwargs(self) -> dict:
		return {
			"max_connections": self.max_connections,
			"timeout": self.timeout,
			"socket_connect_timeout": self.socket_connect_timeout,
			"socket_timeout": self.socket_timeout,
			"retry_on_timeout": self.retry_on_timeout,
			"health_check_interval": self.health_check_interval,
		}


class CoreSettings(BaseSettings):
	product: str = "bc-core"
	project_name: str = "BC Core"
	bc_version: str = _LIB_VERSION
	version: str = "0.0.1"
	debug: bool = True
	timezone: ZoneInfo = ZoneInfo("Asia/Almaty")

	# Пути — проект может переопределить через наследование
	base_url: str
	app_dir: Path = BASE_DIR / "app"
	logger_base_path: Path = BASE_DIR / "logs"
	media_path: Path = BASE_DIR / "media"
	media_url: str = "/media"
	docs_url: str | None = "/docs"
	cache_dir: Path = LIB_DIR / ".cache"

	db: Optional[DatabaseConfig] = None
	oauth: Optional[OAuthConfig] = None
	cookie: CookieConfig = CookieConfig()
	cors: CORSConfig = CORSConfig()
	bc_redis: Optional[RedisConfig] = None
	permissions: PermissionsConfig = PermissionsConfig()

	model_config = SettingsConfigDict(
		env_file=".env",
		env_file_encoding="utf-8",
		env_nested_delimiter="__", 
		extra="ignore"
	)

	def __init_subclass__(cls, **kwargs) -> None:
		super().__init_subclass__(**kwargs)
		get_settings.cache_clear()

_settings_factory: Optional[Callable] = None


def init_settings(factory: callable):
	"""An project can registered own factory settings.

	Example:
		from bc_fastapi.core.settings import CoreSettings, init_settings

		class AppSettings(CoreSettings):
			telegram_token: str

		init_settings(AppSettings)
	"""
	global _settings_factory
	_settings_factory = factory


@lru_cache
def get_settings() -> CoreSettings:
	if _settings_factory is None:
		warnings.warn(
			"Settings factory is not initialized! Call `init_settings(...)` at the application startup.",
			category=RuntimeWarning,
			stacklevel=2
		)
		return CoreSettings()

	return _settings_factory()