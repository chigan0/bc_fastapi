from typing import Optional
from uuid import UUID

from sqlalchemy import String, Index
from sqlalchemy import UUID as SQLUUID
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from bc_fastapi.core.database import Base
from bc_fastapi.core.database.mixins import UUIDMixin, TimestampMixin


class DraftModel(Base, UUIDMixin, TimestampMixin):
	__tablename__ = "drafts"

	id:           Mapped[int]            = mapped_column(primary_key=True, index=True)
	entity_type:  Mapped[str]            = mapped_column(String(50), index=True)
	title:        Mapped[Optional[str]]  = mapped_column(String(500), nullable=True, index=True)
	lookup_1:     Mapped[Optional[str]]  = mapped_column(String(255), nullable=True, index=True)
	lookup_2:     Mapped[Optional[str]]  = mapped_column(String(255), nullable=True, index=True)
	lookup_3:     Mapped[Optional[str]]  = mapped_column(String(255), nullable=True, index=True)
	lookup_4:     Mapped[Optional[str]]  = mapped_column(String(255), nullable=True, index=True)
	lookup_5:     Mapped[Optional[str]]  = mapped_column(String(255), nullable=True, index=True)
	creator_uuid: Mapped[Optional[UUID]] = mapped_column(SQLUUID(as_uuid=True), nullable=True, index=True)
	data:         Mapped[dict]           = mapped_column(JSONB, nullable=False, default=dict)

	__table_args__ = (
		Index("ix_drafts_entity_type_lookup_1",  "entity_type", "lookup_1"),
		Index("ix_drafts_entity_type_creator",   "entity_type", "creator_uuid"),
	)
