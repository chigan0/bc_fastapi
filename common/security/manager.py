from datetime import timedelta, datetime, timezone
from typing import TypeVar, Generic, Callable, Optional, Any

import jwt
from fastapi import Request, Depends, HTTPException

from starlette import status

from .core import JWTHandler
from .context import current_token
from .jwks import fetch_public_key_pem
from .token_extractor import TokenExtractor
from .dto import TokenSource, TokenType

PayloadModel = TypeVar("PayloadModel")
PayloadLoader = Callable[[dict], PayloadModel | None]

# Совпадают с дефолтами OAuthConfig (bc_fastapi/core/settings.py) — держим согласованными.
_DEFAULT_ACCESS_EXPIRE = timedelta(minutes=15)
_DEFAULT_REFRESH_EXPIRE = timedelta(days=7)


class JWTValidator(Generic[PayloadModel]): 
	def __init__(
		self,
		manager: "AuthManager[PayloadModel]",
		token_extractor: Callable[[], Optional[str]],
		required_type: Optional[str],
	):
		self.manager = manager
		self.token_extractor = token_extractor
		self.required_type = required_type

	async def __call__(
		self,
		request: Request,
		authorization: Optional[str] = Depends(TokenExtractor.oauth2_scheme)
	) -> PayloadModel:
		self.manager._check_initialized()

		token = self.token_extractor(request, authorization)

		if not token:
			raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token required")

		payload, sig_error = self._decode(token)

		if sig_error and self.manager._jwks_url:
			refreshed = await self.manager._try_refresh_jwks()
			if refreshed:
				payload, _ = self._decode(token)

		if not payload:
			raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")

		if self.required_type and payload.get("token_type") != self.required_type:
			raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Invalid token type, required: '{self.required_type}'")

		user: Optional[PayloadModel] = self.manager._payload_loader(payload)

		if not user:
			raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Could not load user from payload")

		current_token.set(user)
		return user

	def _decode(self, token: str) -> tuple[Optional[dict], bool]:
		"""Returns (payload, is_signature_error)."""
		try:
			return self.manager.jwt_handler.decode_raising(token), False
		except jwt.InvalidSignatureError:
			return None, True
		except jwt.PyJWTError:
			return None, False


class AuthManager(Generic[PayloadModel]): 
	_instance: Optional["AuthManager"] = None
 
	def __new__(cls: "AuthManager"):
		if cls._instance is None:
			cls._instance = super().__new__(cls)

		return cls._instance

	def __init__(self):
		if hasattr(self, 'jwt_handler') and self.jwt_handler is not None:
			return

		self.jwt_handler: Optional[JWTHandler] = None
		self._payload_loader: PayloadLoader = lambda payload: payload
		self.is_initialized = False
		self._jwks_url: Optional[str] = None
		self._jwks_cooldown: timedelta = timedelta(minutes=5)
		self._last_jwks_fetch: Optional[datetime] = None

	def init_app(
		self,
		public_key: str,
		private_key: Optional[str] = None,
		payload_loader: Optional[PayloadLoader] = None,
		access_token_expire: Optional[timedelta] = None,
		refresh_token_expire: Optional[timedelta] = None,
	) -> 'AuthManager':
		if self.is_initialized:
			raise RuntimeError("AuthManager has already been initialized")

		self.jwt_handler = JWTHandler(public_key=public_key, private_key=private_key)
		self._payload_loader = payload_loader or self._payload_loader
		self._access_token_expire = access_token_expire if access_token_expire is not None else _DEFAULT_ACCESS_EXPIRE
		self._refresh_token_expire = refresh_token_expire if refresh_token_expire is not None else _DEFAULT_REFRESH_EXPIRE
		self.is_initialized = True

		return self

	async def init_from_jwks(
		self,
		jwks_url: str,
		payload_loader: Optional[PayloadLoader] = None,
		access_token_expire: Optional[timedelta] = None,
		refresh_token_expire: Optional[timedelta] = None,
	) -> 'AuthManager':
		if self.is_initialized:
			raise RuntimeError("AuthManager has already been initialized")

		public_key = await fetch_public_key_pem(jwks_url)

		self.jwt_handler = JWTHandler(public_key=public_key)
		self._payload_loader = payload_loader or self._payload_loader
		self._access_token_expire = access_token_expire if access_token_expire is not None else _DEFAULT_ACCESS_EXPIRE
		self._refresh_token_expire = refresh_token_expire if refresh_token_expire is not None else _DEFAULT_REFRESH_EXPIRE
		self._jwks_url = jwks_url
		self._last_jwks_fetch = datetime.now(timezone.utc)
		self.is_initialized = True

		return self

	async def _try_refresh_jwks(self) -> bool:
		now = datetime.now(timezone.utc)
		if self._last_jwks_fetch and (now - self._last_jwks_fetch) < self._jwks_cooldown:
			return False

		self._last_jwks_fetch = now

		try:
			new_pem = await fetch_public_key_pem(self._jwks_url)
			self.jwt_handler.public_key = new_pem
			return True
		except Exception:
			return False

	@staticmethod
	def _is_initialized(func: Callable):     
		def wrapper(*args, **kwargs):
			instance = AuthManager._instance

			if not instance:
				raise RuntimeError("AuthManager was not initialized.")

			instance._check_initialized()
			return func(*args, **kwargs)
		return wrapper

	def _check_initialized(self) -> None:
		if not self.is_initialized or not self.jwt_handler:
			raise RuntimeError("AuthManager was not initialized.")

	def get_validator(
		self,
		required_type: TokenType,
		source: TokenSource = TokenSource.HEADER,
		cookie_name: Optional[str] = None,
	) -> JWTValidator[PayloadModel]:
		
		return JWTValidator(
			manager=self,
			token_extractor=TokenExtractor(source=source, cookie_name=cookie_name),
			required_type=required_type,
		)
  
	def _validate_token(self, token: str, token_type: TokenType) -> dict:
		self._check_initialized()
		payload = self.jwt_handler.decode(token)
		
		if not payload or payload.get("token_type") != token_type.value:
			raise HTTPException(
				status_code=status.HTTP_401_UNAUTHORIZED,
				detail="Invalid or expired token"
			)

		return payload

	def validate_access_token(self, token: str) -> dict:
		return self._validate_token(token, TokenType.ACCESS)

	def validate_refresh_token(self, token: str) -> dict:
		return self._validate_token(token, TokenType.REFRESH)

	def validate_service_token(self, token: str) -> dict:
		return self._validate_token(token, TokenType.SERVICE)
 
	@property
	def require_access_token(self) -> JWTValidator[PayloadModel]:
		return self.get_validator(required_type=TokenType.ACCESS)

	@property
	def require_service(self) -> JWTValidator[PayloadModel]:
		return self.get_validator(required_type=TokenType.SERVICE)

	@property
	def require_refresh(self) -> JWTValidator[PayloadModel]:
		return self.get_validator(
			required_type=TokenType.REFRESH,
			source=TokenSource.COOKIE,
			cookie_name="refreshToken"
		)

	@_is_initialized
	def create_access_token(
		self, 
		sub: Any, 
		expires_delta: Optional[timedelta] = None, 
		**kwargs
	) -> str:
		if expires_delta is None:
			expires_delta = self._access_token_expire

		return self.jwt_handler.encode(
			sub,
			kwargs,
			expires_delta,
			token_type=TokenType.ACCESS
		)

	@_is_initialized
	def create_refresh_token(
		self,
		sub: Any,
		expires_delta: Optional[timedelta] = None,
		**kwargs
	) -> str:
		if expires_delta is None:
			expires_delta = self._refresh_token_expire

		return self.jwt_handler.encode(
			sub,
			kwargs,
			expires_delta,
			token_type=TokenType.REFRESH
		)

	@_is_initialized
	def create_service_token(
		self,
		sub: Any,
		expires_delta: Optional[timedelta] = None,
		**kwargs
	) -> str:
		if expires_delta is None:
			expires_delta = self._access_token_expire

		return self.jwt_handler.encode(
			sub,
			kwargs,
			expires_delta,
			token_type=TokenType.SERVICE
		)
