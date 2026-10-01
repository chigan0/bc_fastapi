"""Тестовые модели/сервисы для common/base_repository.py и common/crud/*.

Свой DeclarativeBase — таблицы bcf_test_* не попадают в метаданные
приложения; conftest создаёт их на время прогона и удаляет после."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Index, MetaData, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from bc_fastapi.common.crud import BaseCrudService
from bc_fastapi.common.crud.enums import DeleteMode
from bc_fastapi.core.database import Base, SoftDeleteMixin, UUIDMixin


class TestBase(Base):
	"""Наследник Base (PaginatedResponse проверяет isinstance(Base)), но со
	своим MetaData — bcf_test_* не попадают в Base.metadata приложения."""

	__abstract__ = True
	__test__ = False  # не коллектится pytest'ом как тест-класс
	metadata = MetaData()


class SoftItem(TestBase, UUIDMixin, SoftDeleteMixin):
	"""Все виды unique, которые должен находить _unique_key_sets."""

	__tablename__ = "bcf_test_soft_item"
	__table_args__ = (
		UniqueConstraint("grp", "slot"),  # составной constraint
		# Явный unique-индекс: виден ТОЛЬКО в table.indexes (column.unique=False).
		Index("bcf_test_soft_item_ref_uq", "ref", unique=True),
	)

	id: Mapped[int] = mapped_column(primary_key=True)
	name: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # unique-индекс
	code: Mapped[str | None] = mapped_column(String(64), unique=True)  # unique-колонка
	# Атрибут маппера != имя колонки в БД.
	label: Mapped[str | None] = mapped_column("label_col", String(64), unique=True)
	grp: Mapped[str | None] = mapped_column(String(16))
	slot: Mapped[int | None] = mapped_column()
	ref: Mapped[str | None] = mapped_column(String(64))
	note: Mapped[str | None] = mapped_column(String(64))


class HardItem(TestBase, UUIDMixin):
	__tablename__ = "bcf_test_hard_item"

	id: Mapped[int] = mapped_column(primary_key=True)
	name: Mapped[str] = mapped_column(String(64), unique=True, index=True)


class ItemCreate(BaseModel):
	name: str
	code: str | None = None
	label: str | None = None
	grp: str | None = None
	slot: int | None = None
	ref: str | None = None
	note: str | None = None


class ItemUpdate(BaseModel):
	name: str | None = None
	code: str | None = None
	label: str | None = None
	grp: str | None = None
	slot: int | None = None
	ref: str | None = None
	note: str | None = None


class ItemPublic(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	uuid: UUID
	name: str
	note: str | None = None
	is_deleted: bool = False


class HardItemCreate(BaseModel):
	name: str


class SoftItemService(BaseCrudService[SoftItem, ItemCreate, ItemUpdate]):
	model = SoftItem
	delete_mode = DeleteMode.SOFT


class HardItemService(BaseCrudService[HardItem, HardItemCreate, HardItemCreate]):
	model = HardItem
	delete_mode = DeleteMode.HARD
