from uuid import UUID
from typing import Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from .types import MediaUrl

class BaseDtoApi(BaseModel):
	model_config = ConfigDict(
		alias_generator=to_camel,
		populate_by_name=True,
	)


class BaseDtoApiFOrm(BaseModel):
	model_config = ConfigDict(
		alias_generator=to_camel,
		populate_by_name=True,
		from_attributes=True
	)


class FileBaseMixin(BaseDtoApiFOrm):
	file_name: str
	file_path: MediaUrl
	file_size: Optional[int] = None


class FilePublicMixin(FileBaseMixin):
	"""DTO-аналог FileFieldsMixin (core/database/mixins.py) — наследуйся и добавляй свои поля."""
	uuid:      UUID