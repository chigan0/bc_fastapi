from pydantic import BaseModel


class CacheEntry(BaseModel):
	"""Запись кэша для промпта."""

	mtime: float
	content: str
