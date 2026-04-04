from uuid import UUID
from enum import Enum
from datetime import datetime
from typing import TypedDict, Optional, Literal

from pydantic import BaseModel, EmailStr, Field, validator

# ======= Enums =======

class GrantType(str, Enum):
	CLIENT_CREDENTIALS = "client_credentials"
	REFRESH_TOKEN = "refresh_token"


class ReservationStatus(Enum):
	ACTIVE = "active"
	CANCELLED = "cancelled"


class TaskStatus(str, Enum):
	PENDING = "pending"
	PROCESSING = "processing"
	COMPLETED = "completed"
	FAILED = "failed"

# ======= DTO'S =======

class LoginRequest(BaseModel):
	login: str = Field(max_length=512)
	password: str


class ExchangeCodeRequest(BaseModel):
	code: str = Field(max_length=256)


class TokenPayloadBase(TypedDict):
	sub: str  # Subject (User UUID или Service Client ID)
	jti: UUID
	exp: int
	iat: int


class Token(BaseModel):
	access_token: str
	token_type: str = Field("Bearer", description="Token type")


class AccessTokenPayload(TokenPayloadBase):
	"""Структура payload для access_token пользователя."""
	token_type: Literal["access"]
	username: Optional[str]
	email: EmailStr
	is_superuser: bool
	permissions: list[str]


class RefreshTokenPayload(TokenPayloadBase):
	"""Структура payload для refresh_token."""
	token_type: Literal["refresh"]


class ServiceTokenPayload(TokenPayloadBase):
	"""Структура payload для access_token M2M сервиса."""
	token_type: Literal["service"]


# ======= Microsoft Entra ID =======

class MicrosoftProfile(BaseModel):
	id: str
	display_name: str = Field(alias="displayName")
	given_name: Optional[str] = Field(None, alias="givenName")
	surname: Optional[str] = None
	mail: Optional[EmailStr] = None
	user_principal_name: str = Field(alias="userPrincipalName")
	job_title: Optional[str] = Field(None, alias="jobTitle")
	mobile_phone: Optional[str] = Field(None, alias="mobilePhone")
	office_location: Optional[str] = Field(None, alias="officeLocation")
	business_phones: list[str] = Field(default_factory=list, alias="businessPhones")

	class Config:
		populate_by_name = True

	@validator("mobile_phone", pre=True)
	def normalize_phone(cls, v):
		if v:
			return v.replace(" ", "")
		return v


# ======= API Key DTO'S =======

class TokenRequest(BaseModel):
	grant_type: GrantType 
	client_id: Optional[int] = None
	client_secret: Optional[str] = None
	access_token: Optional[str] = None


class APIKeyBase(BaseModel):
	key_name: str = Field(None, max_length=255, description="Имя ключа для идентификации")
	comment: Optional[str] = Field(None, description="Комментарий или описание ключа")
	rps_limit: Optional[int] = Field(25, ge=0, description="Лимит запросов в секунду (RPS)")


class APIKeyCreate(BaseModel):
	key_name: str = Field(alias="name", description="API Key name")
	comment: Optional[str] = Field(None, description="Description")


class APIKeyPublic(APIKeyBase):
	uuid: UUID
	client_id: int
	created_at: datetime
	updated_at: Optional[datetime] = None
	# owner: UserPublic  

	class Config:
		from_attributes = True


class APIKeyCreateResponse(APIKeyPublic):
	client_secret: str = Field(description="Секретная часть ключа. Отображается только при создании.")
	

class APIKeyToken(BaseModel):
	access_token: str
	token_type: str = Field("Bearer", description="Token type")
	expires_in: int = Field(0, description="Token live time in seconds")
