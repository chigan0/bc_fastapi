from sqlalchemy.ext.asyncio import AsyncSession

from bc_fastapi.common.base_repository import BaseRepository
from .models import APIKey

class ApiKeysRepo(BaseRepository):
	def __init__(self, session: AsyncSession):
		self.model = APIKey
		self.session = session

	async def find_by_client_id_and_hash(self, client_id: int, client_secret_hash: str) -> APIKey | None:
		return await self.get_by(client_id=client_id, secret_hash=client_secret_hash)

	async def find_by_client_id_and_uuid(self, client_id: int, client_uuid: str) -> APIKey | None:
		return await self.get_by(client_id=client_id, uuid=client_uuid)
