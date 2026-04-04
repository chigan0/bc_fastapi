from datetime import datetime 
from typing import Optional

from sqlalchemy import String, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bc_fastapi.core.database import Base, TimestampMixin, UUIDMixin, StatusMixin

class APIKey(Base, TimestampMixin, UUIDMixin, StatusMixin):
	__tablename__ = "api_keys"

	id: Mapped[int] = mapped_column(primary_key=True)
	key_name: Mapped[str] = mapped_column(String(255))

	client_id: Mapped[int] = mapped_column(unique=True, index=True)
	secret_hash: Mapped[str] = mapped_column(String(255))
	rps_limit: Mapped[int] = mapped_column(default=25)
	comment: Mapped[Optional[str]]

	# ==== Relations ====
	user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
	owner: Mapped["User"] = relationship()


class APIUsageStat(Base):
	__tablename__ = "api_usage_stats"
 
	id: Mapped[int] = mapped_column(primary_key=True)
	endpoint: Mapped[str]
	latency_ms: Mapped[float]
	timestamp: Mapped[datetime] = mapped_column(server_default=func.now())
 
	# ==== Relations ====
	api_key_id: Mapped[int] = mapped_column(ForeignKey("api_keys.id", ondelete="CASCADE"), index=True)
