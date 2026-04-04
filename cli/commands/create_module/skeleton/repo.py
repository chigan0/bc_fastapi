from sqlalchemy.ext.asyncio import AsyncSession

from bc_fastapi.common.base_repository import BaseRepository
from .models import {{MODULE_NAME.capitalize}}Model


class {{MODULE_NAME.capitalize}}Repository(BaseRepository):
    def __init__(self, session: AsyncSession):
        super().__init__({{MODULE_NAME.capitalize}}Model, session)
