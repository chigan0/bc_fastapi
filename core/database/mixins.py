from uuid import UUID, uuid4
from datetime import datetime
from typing import Annotated, Optional, Any

from sqlalchemy import (
	DateTime,
	func,
	text,
	JSON,
	String,
	Text,
	Integer,
	Boolean,
	UUID as SQLAlchemyUUID,
	Enum as SQLEnum,
)
from sqlalchemy.orm import Mapped, mapped_column, declared_attr
from sqlalchemy.sql.sqltypes import TIMESTAMP
from sqlalchemy.dialects.postgresql import JSONB

from bc_fastapi.utils.gen import generate_number, GenMode
from ..enums import ChangeRequestType, ChangeRequestStatus, ReviewVote

TIMESTAMPTZ = Annotated[datetime, mapped_column(TIMESTAMP(timezone=True))]
PRIMARY_KEY = Annotated[int, mapped_column(primary_key=True)]
UniversalJSON = JSON().with_variant(JSONB, "postgresql")


class TimestampMixin:
	created_at: Mapped[TIMESTAMPTZ] = mapped_column(server_default=func.now())
	updated_at: Mapped[TIMESTAMPTZ] = mapped_column(
		server_default=func.now(), onupdate=func.now(), server_onupdate=func.now()
	)


class IsActive:
	is_active: Mapped[bool] = mapped_column(default=True)


class SlugMixin:
	"""Публичное название + стабильный машинный идентификатор.

	Для сущностей, у которых есть и человеко-читаемое имя для UI, и
	machine-readable код, на который завязана логика/сравнения (напр.
	Permission: slug="tenant:create", name="Создать тенант").

	slug — то, что раньше обычно называли просто "name" в таких моделях:
	стабильный идентификатор, по нему матчинг/сравнение/FK, unique.
	name — человеко-читаемое название для UI, не обязано быть уникальным.
	"""

	slug: Mapped[str] = mapped_column(String(150), unique=True, index=True)
	name: Mapped[str] = mapped_column(String(255))


class DescriptionMixin:
	"""Опциональное текстовое описание — для любой сущности отдельно от SlugMixin,
	не все обладатели slug/name нуждаются в description, и наоборот."""

	description: Mapped[Optional[str]] = mapped_column(
		Text, nullable=True, default=None
	)


class UUIDMixin:
	uuid: Mapped[UUID] = mapped_column(
		# PG_UUID(as_uuid=True),
		SQLAlchemyUUID(as_uuid=True),
		primary_key=False,
		server_default=text("gen_random_uuid()"),
		nullable=False,
		unique=True,
		index=True,
		default=uuid4,
	)


FileNameStr = Annotated[str, mapped_column(String(512))]
FilePathStr = Annotated[str, mapped_column(Text)]
FileSizeInt = Annotated[Optional[int], mapped_column(Integer, nullable=True)]
ContentHashStr = Annotated[str, mapped_column(String(128))]


class FileFieldsMixin:
	"""
	Метаданные одного файла: имя, путь в storage, размер, хэш содержимого.

	Для модели "один файл = одна строка" (например ContractFileModel) —
	наследуйся напрямую, получишь все 4 колонки с этими именами.

	Для нескольких именованных слотов на одной модели (contract.scan_* /
	contract.source_*) наследование не подходит — имена атрибутов совпадут.
	В этом случае объявляй поля вручную с префиксом, но используй те же
	алиасы (FileNameStr/FilePathStr/FileSizeInt/ContentHashStr), чтобы типы
	и длины колонок не расходились между местами использования:

		scan_file_name: Mapped[Optional[FileNameStr]] = mapped_column(nullable=True)
	"""

	file_name: Mapped[FileNameStr] = mapped_column()
	file_path: Mapped[FilePathStr] = mapped_column()
	file_size: Mapped[FileSizeInt] = mapped_column()
	content_hash: Mapped[ContentHashStr] = mapped_column()


class StatusMixin:
	status: Mapped[str] = mapped_column(
		String(50), default="active", server_default=text("'active'")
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


class RefNumberMixin:
	"""
	Миксин для номера записи (например, BC-482901).
	Переопредели _ref_prefix, _ref_length, _ref_mode в наследнике.
	"""

	_ref_prefix: str = "REF"
	_ref_length: int = 10
	_ref_mode: str = "digits"

	number: Mapped[str] = mapped_column(String(50), unique=True, index=True)

	@classmethod
	def _generate_number(cls) -> str:
		return generate_number(cls._ref_prefix, cls._ref_length, GenMode(cls._ref_mode))


class BaseAuditLogMixin:
	"""
	Универсальный миксин для таблиц аудита.
	Наследник ОБЯЗАН определить поле foreign_key и performed_by_uuid.
	"""

	id: Mapped[PRIMARY_KEY] = mapped_column()

	# Требуем, чтобы наследник обязательно создал эту колонку
	@declared_attr
	def performed_by_uuid(cls) -> Mapped[Any]:
		raise NotImplementedError(
			f"Класс-наследник '{cls.__name__}' обязан явно определить колонку 'performed_by_uuid'"
		)

	action: Mapped[str] = mapped_column(
		String(50), comment="Например: CREATED, UPDATED, DELETED, APPROVED"
	)
	changes: Mapped[dict[str, Any]] = mapped_column(
		UniversalJSON, comment="Слепок изменений (Diff)"
	)
	performed_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), server_default=func.now()
	)


class BaseChangeRequestMixin(UUIDMixin):
	"""
	Универсальный миксин для заявок Maker-Checker.
	Наследник ОБЯЗАН определить поле foreign_key, initiator_uuid и reviewer_uuid.
	"""

	id: Mapped[PRIMARY_KEY] = mapped_column()

	# Требуем от наследника определить инициатора (Maker)
	@declared_attr
	def initiator_uuid(cls) -> Mapped[Any]:
		raise NotImplementedError(
			f"Класс '{cls.__name__}' должен определить 'initiator_uuid'"
		)

	# Требуем от наследника определить проверяющего (Checker)
	@declared_attr
	def reviewer_uuid(cls) -> Mapped[Optional[Any]]:
		raise NotImplementedError()

	# === Используем наши Enums ===
	request_type: Mapped[ChangeRequestType] = mapped_column(
		SQLEnum(ChangeRequestType, native_enum=False, length=50)
	)

	status: Mapped[ChangeRequestStatus] = mapped_column(
		SQLEnum(ChangeRequestStatus, native_enum=False, length=50),
		default=ChangeRequestStatus.PENDING,
	)

	payload: Mapped[dict[str, Any]] = mapped_column(
		UniversalJSON, comment="Новые значения (что хотят сделать)"
	)

	snapshot: Mapped[Optional[dict[str, Any]]] = mapped_column(
		UniversalJSON,
		nullable=True,
		comment="Старое состояние сущности до изменения (null для CREATE)",
	)

	justification: Mapped[Optional[str]] = mapped_column(
		String(1000), nullable=True, comment="Обоснование создания/изменения заявки"
	)

	rejection_reason: Mapped[Optional[str]] = mapped_column(
		String(500), comment="Причина отказа (заполняется при статусе REJECTED)"
	)

	parent_request_id: Mapped[Optional[int]] = mapped_column(
		nullable=True,
		comment="ID предыдущей заявки в цепочке (blockchain-like history)",
	)

	parent_request_uuid: Mapped[Optional[UUID]] = mapped_column(
		nullable=True, comment="UUID предыдущей заявки (для отображения в API без JOIN)"
	)

	block_hash: Mapped[Optional[str]] = mapped_column(
		String(64),
		nullable=True,
		comment="SHA-256: sha256(json(payload) + parent_block_hash)",
	)

	created_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), server_default=func.now()
	)

	reviewed_at: Mapped[Optional[datetime]] = mapped_column(
		DateTime(timezone=True), comment="Дата и время вынесения решения"
	)


class BaseRequestReviewMixin(UUIDMixin):
	id: Mapped[PRIMARY_KEY] = mapped_column()

	@declared_attr
	def reviewer_uuid(cls) -> Mapped[Any]:
		raise NotImplementedError()

	# МАГИЯ: Ядро не знает про роли! Оно требует, чтобы приложение само их определило.
	@declared_attr
	def role(cls) -> Mapped[Any]:
		raise NotImplementedError(
			"Бизнес-логика! Приложение должно определить колонку 'role' со своими Enum"
		)

	vote: Mapped[ReviewVote] = mapped_column(SQLEnum(ReviewVote, native_enum=False))
	comment: Mapped[Optional[str]] = mapped_column(String(500))
	created_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), server_default=func.now()
	)
