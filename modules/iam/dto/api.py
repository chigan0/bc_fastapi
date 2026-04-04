from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, Field


# ── Permission ──

class PermissionPublic(BaseModel):
    uuid: UUID
    name: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Role ──

class RoleCreate(BaseModel):
    name: str = Field(max_length=50)
    permissions: list[UUID] = Field(default_factory=list)


class RoleUpdate(BaseModel):
    name: str | None = Field(None, max_length=50)
    permissions: list[UUID] | None = None


class RolePublic(BaseModel):
    uuid: UUID
    name: str
    is_system: bool
    created_at: datetime
    permissions: list[PermissionPublic] = []

    model_config = {"from_attributes": True}
