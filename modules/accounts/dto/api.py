from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, model_validator

from bc_fastapi.modules.iam.dto.api import RolePublic


class RegisterInput(BaseModel):
    email: EmailStr
    username: str | None = Field(None, max_length=255)
    password: str
    first_name: str | None = Field(None, max_length=76)
    last_name: str | None = Field(None, max_length=76)
    is_superuser: bool = False
    role_uuids: list[UUID] = Field(default_factory=list)


class UserUpdateInput(BaseModel):
    username: str | None = Field(None, max_length=255)
    first_name: str | None = Field(None, max_length=76)
    last_name: str | None = Field(None, max_length=76)


class UserBlockInput(BaseModel):
    reason: str | None = Field(None, max_length=512)


class UserRoleAssign(BaseModel):
    user_uuid: UUID
    role_uuids: list[UUID]


class UserRoleRevoke(BaseModel):
    user_uuid: UUID
    role_uuids: list[UUID]
