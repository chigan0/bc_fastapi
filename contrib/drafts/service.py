from typing import Optional
from uuid import UUID

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from bc_fastapi.api.di import get_db_session

from .dto import DraftCreate, DraftPublic, DraftUpdate
from .registry import DraftRegistry
from .repo import DraftRepository


class DraftService:
	def __init__(self, session: AsyncSession = Depends(get_db_session)):
		self.repo = DraftRepository(session)

	async def create(
		self, 
		entity_type: str, 
		payload: DraftCreate
	) -> DraftPublic:
		meta = DraftRegistry.extract_meta(entity_type, payload.data)
		draft = await self.repo.create({
			"entity_type":  entity_type,
			"data":         payload.data,
			"creator_uuid": payload.creator_uuid,
			**meta,
		})
		
		return DraftPublic.model_validate(draft)

	async def update(self, uuid: UUID, payload: DraftUpdate) -> DraftPublic:
		draft = await self.repo.get_by_uuid(uuid)
		
		if draft is None:
			raise ValueError(f"Draft {uuid} not found")
		
		meta = DraftRegistry.extract_meta(draft.entity_type, payload.data)
		await self.repo.update(draft, {"data": payload.data, **meta})

		return DraftPublic.model_validate(draft)

	async def delete(self, uuid: UUID) -> None:
		draft = await self.repo.get_by_uuid(uuid)

		if draft is None:
			raise ValueError(f"Draft {uuid} not found")
	
		await self.repo.delete(draft)

	async def get(self, uuid: UUID) -> DraftPublic:
		draft = await self.repo.get_by_uuid(uuid)

		if draft is None:
			raise ValueError(f"Draft {uuid} not found")
	
		return DraftPublic.model_validate(draft)

	async def list(
		self,
		entity_type: str,
		creator_uuid: Optional[UUID] = None,
	) -> list[DraftPublic]:
		drafts = await self.repo.list_by_type(entity_type, creator_uuid)
		return [DraftPublic.model_validate(d) for d in drafts]
