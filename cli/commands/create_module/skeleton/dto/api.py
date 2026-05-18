from uuid import UUID
from datetime import datetime

from pydantic import BaseModel

from bc_fastapi.common.base_dto import BaseDtoApi


class {{MODULE_NAME.capitalize}}Create(BaseModel):
    ...


class {{MODULE_NAME.capitalize}}Update(BaseModel):
    ...


class {{MODULE_NAME.capitalize}}Public(BaseDtoApi):
    uuid: UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
