from contextlib import asynccontextmanager
from typing import AsyncContextManager, Callable, Optional

from fastapi import FastAPI

from bc_fastapi.common.logger import LoggerManager
from bc_fastapi.common.security import AuthManager
from bc_fastapi.common.security.dto import AccessTokenPayload
from bc_fastapi.infrastructure.redis import init_redis, close_redis
from bc_fastapi.core.database import init_database, check_database_connection
from bc_fastapi.core.settings import get_settings

_extra_lifespan: Optional[Callable[[FastAPI], AsyncContextManager]] = None


def set_extra_lifespan(fn: Callable[[FastAPI], AsyncContextManager]) -> None:
	global _extra_lifespan
	_extra_lifespan = fn


@asynccontextmanager
async def lifespan(app: FastAPI):
	settings = get_settings()

	if settings.oauth:
		manager = AuthManager[AccessTokenPayload]()
		kwargs = dict(
			payload_loader=lambda payload: AccessTokenPayload(**payload),
			access_token_expire=settings.oauth.access_expire,
			refresh_token_expire=settings.oauth.refresh_expire,
		)

		if settings.oauth.jwks_url:
			await manager.init_from_jwks(jwks_url=settings.oauth.jwks_url, **kwargs)
		else:
			manager.init_app( 
				public_key=settings.oauth.public_key.get_secret_value(),
				private_key=settings.oauth.private_key.get_secret_value() if settings.oauth.private_key else None,
				**kwargs,
			)

	LoggerManager.init_all()

	if settings.db:
		init_database()
		await check_database_connection()

	if settings.bc_redis:
		await init_redis(settings.bc_redis.url, blocking=settings.bc_redis.blocking, **settings.bc_redis.connection_kwargs())

	try:
		if _extra_lifespan:
			async with _extra_lifespan(app):
				yield
		else:
			yield
	finally:
		if settings.bc_redis:
			await close_redis()
