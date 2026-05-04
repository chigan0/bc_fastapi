from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from bc_fastapi.common.security.dto import AccessTokenPayload
from bc_fastapi.common.security import AuthManager
from bc_fastapi.core.settings import get_settings
from bc_fastapi.core.database import async_session_factory


settings = get_settings()
auth_manager = AuthManager[AccessTokenPayload]()
product_name = settings.product
project_name = settings.project_name


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
	async with async_session_factory() as session:
		try:
			yield session
		except Exception:
			await session.rollback()
			raise

