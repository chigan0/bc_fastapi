from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from bc_fastapi.core.database import Base
from bc_fastapi.core.database.mixins import UUIDMixin, TimestampMixin


class Permission(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)  # e.g. "tickets:delete"

    def __repr__(self) -> str:
        return f"<Permission(id={self.id}, name='{self.name}')>"
