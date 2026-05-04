from uuid import UUID, uuid4
from datetime import datetime
from typing import Annotated, Optional

from sqlalchemy import func, text, String, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql.sqltypes import TIMESTAMP
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import declared_attr

from bc_fastapi.utils.gen import generate_number, GenMode

TIMESTAMPTZ = Annotated[datetime, mapped_column(TIMESTAMP(timezone=True))]


class TimestampMixin:
	created_at: Mapped[TIMESTAMPTZ] = mapped_column(server_default=func.now())
	updated_at: Mapped[TIMESTAMPTZ] = mapped_column(
		server_default=func.now(), onupdate=func.now(), server_onupdate=func.now()
	)


class UUIDMixin:
	uuid: Mapped[UUID] = mapped_column(
		PG_UUID(as_uuid=True),
		primary_key=False,
		server_default=text("gen_random_uuid()"),
		nullable=False,
		unique=True,
		index=True,
		default=uuid4,
	)


class StatusMixin:
	status: Mapped[str] = mapped_column(
		String(50), 
		default="active", 
		server_default=text("'active'")
	)

	@property
	def is_active(self) -> bool:
		return self.status == "active"


class SoftDeleteMixin:
	"""
	Миксин для soft delete. Добавляет is_deleted + deleted_at.
	Используется совместно с BaseCrudService (delete_mode = "soft").

	Пример:
	    class Ticket(Base, TimestampMixin, UUIDMixin, StatusMixin, SoftDeleteMixin):
	        ...
	"""
	is_deleted: Mapped[bool] = mapped_column(
		Boolean, default=False, server_default=text("false"), nullable=False, index=True
	)
	deleted_at: Mapped[Optional[datetime]] = mapped_column(
		TIMESTAMP(timezone=True), nullable=True, default=None
	)


class OwnerMixin:
	"""
	Хранит ссылку на владельца через uuid пользователя из oks-id.
	Без FK и relationship — разрешение через OksIdClient.
	"""
	@declared_attr
	def owner_uuid(cls) -> Mapped[UUID | None]:
		return mapped_column(PG_UUID(as_uuid=True), index=True)


class RefNumberMixin:
	"""
	Миксин для номера записи (например, BC-482901).
	Переопредели _ref_prefix, _ref_length, _ref_mode в наследнике.
	"""
	_ref_prefix: str = "REF"
	_ref_length: int = 10
	_ref_mode: str = "digits"

	number: Mapped[str] = mapped_column(
		String(50), unique=True, index=True
	)

	@classmethod
	def _generate_number(cls) -> str:
		return generate_number(cls._ref_prefix, cls._ref_length, GenMode(cls._ref_mode))
