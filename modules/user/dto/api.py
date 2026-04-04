from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from bc_fastapi.modules.iam.dto.api import RolePublic


class UserBase(BaseModel):
	email: EmailStr
	username: str | None = Field(None, max_length=255)

	first_name: str | None = Field(None, max_length=76)
	last_name: str | None = Field(None, max_length=76)

	phone: str | None = None
	is_superuser: bool = False
	avatar: str | None = None


class UserPublic(UserBase):
	uuid: UUID

	model_config = {"from_attributes": True}


class UserMe(UserPublic):
	permissions: list[str] = Field(default_factory=list)


class UserAdmin(UserPublic):
	is_blocked: bool
	blocked_reason: str | None = None
	last_activity: datetime | None = None
	created_at: datetime


class UserDetail(UserAdmin):
	roles: list[RolePublic] = Field(default_factory=list)


class UserRegisterInput(UserBase):
	password: str
	external_id: str | None = None
	phone: str | None = None
