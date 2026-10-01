from datetime import datetime, timezone
from typing import Generic, TypeVar, Type, Optional
from uuid import UUID

from fastapi import Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import UniqueConstraint, and_, or_, inspect as sa_inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from bc_fastapi.api.di import get_db_session
from bc_fastapi.common.base_repository import BaseRepository, PaginatedResponse
from bc_fastapi.common.crud.enums import DeleteMode
from bc_fastapi.core.database import Base, SoftDeleteMixin

ModelType = TypeVar("ModelType", bound=Base)
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)

UNIQUE_CONFLICT_DETAIL = "Record with these unique fields already exists"
ARCHIVED_CONFLICT_DETAIL = "Record with these unique fields exists in archive"


class BaseCrudService(Generic[ModelType, CreateSchemaType, UpdateSchemaType]):
	"""
	Базовый сервис с готовым CRUD. Переопределяй любой метод в наследнике.

	Режим удаления объявляется ЯВНО, дефолта нет (иначе TypeError при
	объявлении класса):
		delete_mode = DeleteMode.HARD  — физически удаляет строку
		delete_mode = DeleteMode.SOFT  — is_deleted=True + deleted_at;
		                                 модель обязана наследовать SoftDeleteMixin

	При SOFT репозиторий сервиса (self.repo) создаётся с hide_deleted=True:
	удалённые строки не видны НИ В ОДНОЙ его выборке. Достать их — только
	явно, include_deleted=True (так работают list_deleted/get_deleted/restore).

	Пример:
		class TicketService(BaseCrudService[Ticket, TicketCreate, TicketUpdate]):
			model = Ticket
			delete_mode = DeleteMode.SOFT
	"""

	model: Type[ModelType]
	repository_class: Type[BaseRepository] = BaseRepository

	# Режим удаления — объявляется в наследнике явно, дефолта нет.
	delete_mode: DeleteMode

	def __init_subclass__(cls, **kwargs):
		super().__init_subclass__(**kwargs)

		mode = getattr(cls, "delete_mode", None)
		if not isinstance(mode, DeleteMode):
			raise TypeError(
				f"{cls.__name__}.delete_mode must be declared as DeleteMode.SOFT or DeleteMode.HARD"
			)

		if mode is DeleteMode.SOFT and not issubclass(cls.model, SoftDeleteMixin):
			raise TypeError(
				f"{cls.__name__}: DeleteMode.SOFT requires {cls.model.__name__} to inherit SoftDeleteMixin"
			)

	def __init__(self, session: AsyncSession = Depends(get_db_session)):
		self.session = session
		self.repo: BaseRepository[ModelType] = self.repository_class(
			self.model, session, hide_deleted=self.delete_mode is DeleteMode.SOFT
		)

	def _require_soft(self) -> None:
		if self.delete_mode is not DeleteMode.SOFT:
			raise RuntimeError(f"{type(self).__name__}: archive/restore require DeleteMode.SOFT")

	@classmethod
	def _unique_key_sets(cls) -> list[tuple[str, ...]]:
		"""Наборы атрибутов модели под unique: UniqueConstraint и unique-индексы.
		Колонка с unique=True попадает в одно из двух сама (без index=True —
		UniqueConstraint, с index=True — unique-индекс). Имена — атрибутов
		маппера, не колонок БД."""
		table = cls.model.__table__
		mapper = sa_inspect(cls.model)

		column_sets = [c.columns for c in table.constraints if isinstance(c, UniqueConstraint)]
		column_sets += [i.columns for i in table.indexes if i.unique]

		key_sets: list[tuple[str, ...]] = []
		for columns in column_sets:
			keys = tuple(sorted(mapper.get_property_by_column(c).key for c in columns))
			if keys not in key_sets:
				key_sets.append(keys)
		return key_sets

	async def _raise_if_archived_conflict(self, values: dict, exclude_uuid: UUID | None = None) -> None:
		"""После IntegrityError при SOFT: если конфликт уникальности — с записью
		в архиве, 409 с её uuid (фронт может предложить восстановить)."""
		if self.delete_mode is not DeleteMode.SOFT:
			return

		matches = [
			and_(*(getattr(self.model, k) == values[k] for k in keys))
			for keys in self._unique_key_sets()
			if all(values.get(k) is not None for k in keys)
		]
		if not matches:
			return

		clauses = [or_(*matches), self.model.is_deleted.is_(True)]
		if exclude_uuid is not None:
			clauses.append(self.model.uuid != exclude_uuid)

		archived = await self.repo.find_all(*clauses, limit=1, include_deleted=True)
		if archived:
			raise HTTPException(
				status.HTTP_409_CONFLICT,
				{
					"message": ARCHIVED_CONFLICT_DETAIL,
					"archivedUuid": str(archived[0].uuid),
				},
			)

	async def list(
		self,
		page: int = 1,
		limit: int = 50,
		filters: list | None = None,
		order_by: list | str = "id",
	) -> PaginatedResponse[ModelType]:
		return await self.repo.find_paginated(
			*(filters or []), page=page, limit=limit, order_by=order_by
		)

	async def get(self, uuid: UUID, filters: Optional[list] = None) -> ModelType:
		results = await self.repo.find_all(self.model.uuid == uuid, *(filters or []), limit=1)
		instance = results[0] if results else None

		if not instance:
			raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")

		return instance

	async def create(self, data: CreateSchemaType) -> ModelType:
		values = data.model_dump()
		try:
			return await self.repo.create(values, autocommit=True)

		except IntegrityError:
			await self.session.rollback()
			await self._raise_if_archived_conflict(values)
			raise HTTPException(status.HTTP_409_CONFLICT, UNIQUE_CONFLICT_DETAIL)

	async def update(self, uuid: UUID, data: UpdateSchemaType) -> ModelType:
		instance = await self.get(uuid)
		changes = data.model_dump(exclude_unset=True)

		await self.before_update(instance, changes)

		# Снимок ДО коммита: после rollback instance протухает.
		unique_keys = {k for keys in self._unique_key_sets() for k in keys}
		values = {**{k: getattr(instance, k) for k in unique_keys}, **changes}

		is_dirty = await self.repo.update(instance, changes)

		if is_dirty:
			try:
				await self.session.commit()
			except IntegrityError:
				await self.session.rollback()
				await self._raise_if_archived_conflict(values, exclude_uuid=uuid)
				raise HTTPException(status.HTTP_409_CONFLICT, UNIQUE_CONFLICT_DETAIL)

			await self.session.refresh(instance)

		return instance

	# ── Хуки: переопредели в наследнике, по умолчанию ничего не делают ─────

	async def before_update(self, instance: ModelType, changes: dict) -> None:
		"""instance — ещё со СТАРЫМИ значениями, changes — что пришло в запросе
		(только переданные поля). Ничего не записано: исключение здесь —
		отказ без изменений."""

	async def before_soft_delete(self, instance: ModelType) -> None:
		"""Запись уже помечена удалённой, коммита ещё не было. Исключение
		здесь — откат: запись остаётся живой."""

	async def after_restore(self, instance: ModelType) -> None:
		"""Запись уже восстановлена и закоммичена."""

	async def delete(self, uuid: UUID) -> None:
		instance = await self.get(uuid)

		if self.delete_mode is DeleteMode.SOFT:
			await self.repo.update(
				instance, {"is_deleted": True, "deleted_at": datetime.now(timezone.utc)}
			)
			try:
				await self.before_soft_delete(instance)
			except Exception:
				await self.session.rollback()
				raise
		else:
			await self.session.delete(instance)

		await self.session.commit()

	async def list_deleted(
		self,
		page: int = 1,
		limit: int = 50,
		filters: list | None = None,
		order_by: list | str = "id",
	) -> PaginatedResponse[ModelType]:
		"""Архив — только удалённые записи."""
		self._require_soft()
		return await self.repo.find_paginated(
			*(filters or []),
			self.model.is_deleted.is_(True),
			page=page,
			limit=limit,
			order_by=order_by,
			include_deleted=True,
		)

	async def get_deleted(self, uuid: UUID) -> ModelType:
		self._require_soft()
		instance = await self.repo.get_by(
			self.model.uuid == uuid, self.model.is_deleted.is_(True), include_deleted=True
		)
		if not instance:
			raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found in archive")
		return instance

	async def restore(self, uuid: UUID) -> ModelType:
		"""Возвращает запись из архива. Не удалённая / несуществующая — 404."""
		instance = await self.get_deleted(uuid)

		await self.repo.update(instance, {"is_deleted": False, "deleted_at": None})
		await self.session.commit()
		await self.session.refresh(instance)

		await self.after_restore(instance)
		return instance
