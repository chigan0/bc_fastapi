from uuid import UUID
from datetime import datetime

from pydantic import BaseModel


class {{MODULE_NAME.capitalize}}Create(BaseModel):
    ...


class {{MODULE_NAME.capitalize}}Update(BaseModel):
    ...


class {{MODULE_NAME.capitalize}}Public(BaseModel):
    uuid: UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
