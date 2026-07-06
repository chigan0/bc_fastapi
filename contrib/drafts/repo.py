from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bc_fastapi.common.base_repository import BaseRepository

from .model import DraftModel


class DraftRepository(BaseRepository[DraftModel]):
	def __init__(self, session: AsyncSession):
		super().__init__(DraftModel, session)

	async def get_by_uuid(self, uuid: UUID) -> Optional[DraftModel]:
		return await self.get_by(self.model.uuid == uuid)

	async def list_by_type(
		self,
		entity_type: str,
		creator_uuid: Optional[UUID] = None,
	) -> list[DraftModel]:
		filters = [self.model.entity_type == entity_type]
		if creator_uuid is not None:
			filters.append(self.model.creator_uuid == creator_uuid)
		return await self.find_all(*filters)

	async def find_by_lookup(
		self,
		entity_type: str,
		lookup_1: Optional[str] = None,
		lookup_2: Optional[str] = None,
		lookup_3: Optional[str] = None,
		lookup_4: Optional[str] = None,
		lookup_5: Optional[str] = None,
	) -> list[DraftModel]:
		filters = [self.model.entity_type == entity_type]
		for col, val in [
			(self.model.lookup_1, lookup_1),
			(self.model.lookup_2, lookup_2),
			(self.model.lookup_3, lookup_3),
			(self.model.lookup_4, lookup_4),
			(self.model.lookup_5, lookup_5),
		]:
			if val is not None:
				filters.append(col == val)
		return await self.find_all(*filters)
