from uuid import UUID
from enum import Enum
from typing import TypedDict, Optional, Literal

from pydantic import BaseModel, EmailStr, Field

from bc_fastapi.common.base_dto import BaseDtoApi


class TokenSource(str, Enum):
	HEADER = "header"
	COOKIE = "cookie"


class TokenType(str, Enum):
	ACCESS = "access"
	REFRESH = "refresh"
	SERVICE = "service"


class TokenPayloadBase(TypedDict):
	sub: str
	jti: UUID
	exp: int
	iat: int


class AccessTokenPayload(TokenPayloadBase, total=False):
	token_type: Literal["access"]
	username: Optional[str]
	email: EmailStr
	is_superuser: bool
	permissions: list[str]
	meta: dict


class RefreshTokenPayload(TokenPayloadBase):
	token_type: Literal["refresh"]


class ServiceTokenPayload(TokenPayloadBase):
	token_type: Literal["service"]


class Token(BaseDtoApi):
	access_token: str
	token_type: str = Field("Bearer", description="Token type")
