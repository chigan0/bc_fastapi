from typing import Optional
from datetime import datetime

from sqlalchemy import String, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from bc_fastapi.core.database import Base, TimestampMixin, UUIDMixin

class User(Base, TimestampMixin, UUIDMixin):
	__tablename__ = 'users'

	id: Mapped[int] = mapped_column(primary_key=True, index=True)

	email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
	username: Mapped[Optional[str]] = mapped_column(String(150), unique=True, index=True)
	
	hashed_password: Mapped[str]

	first_name: Mapped[Optional[str]] = mapped_column(String(76))
	last_name: Mapped[Optional[str]] = mapped_column(String(76))
	phone: Mapped[Optional[str]] = mapped_column(String(50), default=None)
	
	is_superuser: Mapped[bool] = mapped_column(default=False)
	is_blocked: Mapped[bool] = mapped_column(default=False)
	blocked_reason: Mapped[Optional[str]] = mapped_column(String(512), default=None)
	external_id: Mapped[Optional[str]] = mapped_column(String(255), unique=True, index=True, default=None)
	avatar: Mapped[Optional[str]] = mapped_column(String(512), default=None)
	last_activity: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=None)

	def __repr__(self) -> str:
		return f"<Users(id={self.id}, email='{self.email}')>"
