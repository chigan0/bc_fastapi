from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String

from bc_fastapi.core.database import Base
from bc_fastapi.core.database.mixins import UUIDMixin, TimestampMixin, SoftDeleteMixin


class {{MODULE_NAME.capitalize}}Model(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "{{MODULE_NAME}}_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    # name: Mapped[str] = mapped_column(String(255))
