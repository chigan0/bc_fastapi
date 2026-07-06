from typing import Any, Optional
from uuid import UUID

from pydantic import ConfigDict

from bc_fastapi.common.base_dto import BaseDtoApiFOrm


class DraftPublic(BaseDtoApiFOrm):
	uuid:         UUID
	entity_type:  str
	title:        Optional[str]
	lookup_1:     Optional[str]
	lookup_2:     Optional[str]
	lookup_3:     Optional[str]
	lookup_4:     Optional[str]
	lookup_5:     Optional[str]
	creator_uuid: Optional[UUID]
	data:         dict[str, Any]


class DraftCreate(BaseDtoApiFOrm):
	data:         dict[str, Any]
	creator_uuid: Optional[UUID] = None


class DraftUpdate(BaseDtoApiFOrm):
	data: dict[str, Any]
