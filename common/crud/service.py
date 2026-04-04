from datetime import datetime, timezone
from typing import Generic, TypeVar, Type, Literal, Any, Optional
from uuid import UUID

from fastapi import Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from bc_fastapi.api.di import get_db_session
from bc_fastapi.common.base_repository import BaseRepository, PaginatedResponse
from bc_fastapi.core.database import Base

ModelType = TypeVar("ModelType", bound=Base)
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)


class BaseCrudService(Generic[ModelType, CreateSchemaType, UpdateSchemaType]):
	"""
	Базовый сервис с готовым CRUD. Переопределяй любой метод в наследнике.

	Режимы удаления:
	    delete_mode = "soft"  — помечает запись (дефолт)
	    delete_mode = "hard"  — физически удаляет

	Настройка soft delete:
	    soft_delete_field = "is_deleted"   # поле модели
	    soft_delete_value = True           # значение при удалении

	    # Или через status:
	    soft_delete_field = "status"
	    soft_delete_value = "deleted"

	Пример:
	    class TicketService(BaseCrudService[Ticket, TicketCreate, TicketUpdate]):
	        model = Ticket
	        delete_mode = "soft"            # дефолт, можно не писать
	        soft_delete_field = "is_deleted"
	        soft_delete_value = True
	"""

	model: Type[ModelType]
	repository_class: Type[BaseRepository] = BaseRepository

	# Режим удаления
	delete_mode: Literal["soft", "hard"] = "soft"

	# Поле и значение для soft delete (можно переопределить)
	soft_delete_field: str = "is_deleted"
	soft_delete_value: Any = True

	def __init__(self, session: AsyncSession = Depends(get_db_session)):
		self.session = session
		self.repo: BaseRepository[ModelType] = self.repository_class(self.model, session)

	async def list(
		self,
		page: int = 1,
		limit: int = 50,
		filters: list | None = None,
		order_by: list | str = "id",
	) -> PaginatedResponse[ModelType]:
		clauses = [*filters] if filters else []

		# Автоматически исключаем удалённые записи при soft delete
		if self.delete_mode == "soft":
			field = getattr(
				self.model,
				self.soft_delete_field,
				None
			)

			if field is not None:
				clauses.append(field != self.soft_delete_value)

		return await self.repo.find_paginated(*clauses, page=page, limit=limit, order_by=order_by)

	async def get(self, uuid: UUID, filters: Optional[list] = None) -> ModelType:
		clauses = [self.model.uuid == uuid]

		if filters:
			clauses.extend(filters)

		if self.delete_mode == "soft":
			field = getattr(self.model, self.soft_delete_field, None)
			if field is not None:
				clauses.append(field != self.soft_delete_value)

		results = await self.repo.find_all(*clauses, limit=1)
		instance = results[0] if results else None

		if not instance:
			raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")

		return instance

	async def create(self, data: CreateSchemaType) -> ModelType:
		try:
			return await self.repo.create(
				data.model_dump(), 
				autocommit=True
			)
		
		except IntegrityError:
			await self.session.rollback()
			raise HTTPException(status.HTTP_409_CONFLICT, "Record with these unique fields already exists")

	async def update(self, uuid: UUID, data: UpdateSchemaType) -> ModelType:
		instance = await self.get(uuid)
		is_dirty = await self.repo.update(instance, data.model_dump(exclude_unset=True))

		if is_dirty:
			await self.session.commit()
			await self.session.refresh(instance)

		return instance

	async def delete(self, uuid: UUID) -> None:
		instance = await self.get(uuid)

		if self.delete_mode == "soft":
			update_data: dict[str, Any] = {self.soft_delete_field: self.soft_delete_value}

			# Если модель имеет deleted_at — проставляем время
			if hasattr(instance, "deleted_at"):
				update_data["deleted_at"] = datetime.now(timezone.utc)

			await self.repo.update(instance, update_data)
			await self.session.commit()

		else:
			await self.session.delete(instance)
			await self.session.commit()
