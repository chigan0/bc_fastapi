from contextlib import asynccontextmanager
from typing import AsyncContextManager, Callable, Optional

from fastapi import FastAPI

from bc_fastapi.common.logger import LoggerManager
from bc_fastapi.common.security import AuthManager
from bc_fastapi.modules.auth.dto import AccessTokenPayload
from bc_fastapi.core.database import check_database_connection
from bc_fastapi.core.settings import get_settings

_extra_lifespan: Optional[Callable[[FastAPI], AsyncContextManager]] = None


def set_extra_lifespan(fn: Callable[[FastAPI], AsyncContextManager]) -> None:
	global _extra_lifespan
	_extra_lifespan = fn


@asynccontextmanager
async def lifespan(app: FastAPI):
	settings = get_settings()

	AuthManager[AccessTokenPayload]().init_app(
		secret_key=settings.oauth.secret_key.get_secret_value(),
		payload_loader=lambda payload: AccessTokenPayload(**payload),
		access_token_expire=settings.oauth.access_expire,
		refresh_token_expire=settings.oauth.refresh_expire,
	)

	LoggerManager.init_all()

	await check_database_connection()

	if _extra_lifespan:
		async with _extra_lifespan(app):
			yield
	else:
		yield
