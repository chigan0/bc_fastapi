import secrets
from random import randint
from hashlib import sha256
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from bc_fastapi.common.security import verify_password
from bc_fastapi.modules.user.services import UserService
from bc_fastapi.infrastructure.http.entra import EntraIDClient
from bc_fastapi.infrastructure.storage import FileStorage
from bc_fastapi.api.di import get_db_session, entra_client, storage
from bc_fastapi.common.base_service import BaseService
from .repo import ApiKeysRepo
from .models import APIKey
from bc_fastapi.modules.user.dto.internal import UserRegisterInput
from .dto import (
	LoginRequest,
	MicrosoftProfile,
	APIKeyCreate,
	APIKeyCreateResponse,
	APIKeyPublic
)

class AuthService(BaseService):
	def __init__(
		self,
		user_service: UserService = Depends(),
		session: AsyncSession = Depends(get_db_session),  
	):
		self.session = session
		self.user_service = user_service

	async def get_user(self, uuid: str, auto_except: bool = True):
		return await self.user_service.get_user(uuid, auto_except=auto_except)

	async def touch_activity(self, user):
		user.last_activity = datetime.now(timezone.utc)
		await self.session.commit()

	async def authenticate_user(self, auth_data: LoginRequest):# -> User | None: 
		user = await self.user_service.user_by_username_or_email(auth_data.login, auth_data.login)

		if not user or not verify_password(auth_data.password, user.hashed_password):
			return None

		return user


class SSOService:
	def __init__(
		self,
		entra: EntraIDClient = Depends(lambda: entra_client),
		user_service: UserService = Depends(),
		file_storage: FileStorage = Depends(lambda: storage),
	):
		self.entra = entra
		self.user_service = user_service
		self.storage = file_storage

	def get_authorization_url(self) -> str:
		return self.entra.get_authorization_url()

	def validate_state(self, state: str) -> bool:
		return self.entra.consume_state(state)

	async def exchange_code(self, code: str) -> dict:
		return await self.entra.exchange_code(code)

	async def get_profile(self, access_token: str) -> MicrosoftProfile:
		data = await self.entra.get_profile(access_token)
		return MicrosoftProfile(**data)

	async def fetch_avatar(self, access_token: str) -> str | None:
		photo = await self.entra.get_photo(access_token)

		if not photo:
			return None

		data, content_type = photo
		ext = content_type.split("/")[-1]
		uploaded = await self.storage.save(data, f"avatar.{ext}", content_type, folder="avatars")

		return self.storage.public_url(uploaded.storage_path)

	async def authenticate_or_register(self, profile: MicrosoftProfile, access_token: str):
		user = await self.user_service.get_by_external_id(profile.id)

		if user:
			return user

		avatar = await self.fetch_avatar(access_token)

		user_data = UserRegisterInput(
			email=profile.mail,
			username=profile.user_principal_name,
			first_name=profile.given_name,
			last_name=profile.surname,
			password=secrets.token_urlsafe(32),
			external_id=profile.id,
			phone=profile.mobile_phone,
			avatar=avatar,
		)

		return await self.user_service.register_user(user_data)


class ApiKeysService(BaseService):
	def __init__(self, session: AsyncSession = Depends(get_db_session)):
		self.session = session
		self.repo = ApiKeysRepo(session)

	@staticmethod
	def create_client_id(length: int = 8) -> int:
		return randint(10 ** (length - 1), (10 ** length) - 1)

	@staticmethod
	def secret_to_hash(secret: str) -> str:
		return sha256(secret.encode()).hexdigest()

	@classmethod
	def generate_api_secret(cls, bytes: int = 64) -> str:
		secret = f"bc-core-{secrets.token_hex(bytes)}"
		return secret, cls.secret_to_hash(secret)

	def _authenticate_api_key(self, api_key: APIKey) -> APIKey:
		if not api_key:
			raise HTTPException(
				status_code=status.HTTP_401_UNAUTHORIZED,
				detail="Invalid client credentials",
			)

		if not api_key.is_active:
			raise HTTPException(
				status_code=status.HTTP_403_FORBIDDEN,
				detail="API Key is inactive or revoked",
			)

		return api_key

	async def authenticate_service(self, client_id: int, client_secret: str) -> APIKeyPublic:
		api_key = self._authenticate_api_key(
			await self.repo.find_by_client_id_and_hash(client_id, self.secret_to_hash(client_secret))
		)

		return APIKeyPublic(
			uuid=api_key.uuid,
			client_id=api_key.client_id,
			created_at=api_key.created_at,
		)

	async def refresh_token(self, client_id: int, client_uuid: str) -> APIKeyPublic:
		api_key = self._authenticate_api_key(
			await self.repo.find_by_client_id_and_uuid(client_id, client_uuid)
		)

		return APIKeyPublic(
			uuid=api_key.uuid,
			client_id=api_key.client_id,
			created_at=api_key.created_at,
		)

	async def create_api_key(self, user, api_key_data: APIKeyCreate):
		client_id = self.create_client_id()
		secret, secret_hash = self.generate_api_secret()

		db_data = {
			**api_key_data.model_dump(),
			"user_id": user.id,
			"client_id": client_id,
			"secret_hash": secret_hash,
		}

		api_key: APIKey = await self.repo.create(db_data)
		await self.session.commit() 

		return APIKeyCreateResponse(
			**api_key_data.model_dump(),
			client_id=client_id,
			client_secret=secret,
			uuid=api_key.uuid,
			rps_limit=api_key.rps_limit,
			created_at=api_key.created_at,
			updated_at=api_key.updated_at
		)
