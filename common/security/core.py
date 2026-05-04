from copy import deepcopy
from uuid import UUID, uuid4
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import jwt

from .dto import TokenType

class JWTHandler:
	def __init__(self, public_key: str, private_key: Optional[str] = None, algorithm: str = "ES256"):
		self.public_key = public_key
		self.private_key = private_key
		self.algorithm = algorithm
  
	@staticmethod
	def unix_time(additi_sec: timedelta = timedelta(seconds=0)) -> int:
		utc_now = datetime.now(timezone.utc) + additi_sec
		return round(utc_now.timestamp())

	def encode(
		self, 
		sub: str | UUID,
		payload: dict, 
		expires_delta: timedelta = timedelta(minutes=5),
		token_type: str = TokenType.ACCESS,
		jti: bool = True,
		iat: bool = True,
	) -> str:
		sub_tmp = sub
 
		if isinstance(sub_tmp, UUID):
			sub_tmp = str(sub_tmp)
     
		auto_payload = {
			"sub": sub_tmp,
			"token_type": token_type,
			"jti": str(uuid4()) if jti else None,
			"exp": self.unix_time(expires_delta),
			"iat": self.unix_time() if iat else None,
		}
	
		payload_ = deepcopy(payload)
		payload_.update({k: v for k, v in auto_payload.items() if v is not None})

		if not self.private_key:
			raise RuntimeError("Private key is not set — this service cannot issue tokens.")
		
		return jwt.encode(payload_, self.private_key, algorithm=self.algorithm)

	def decode(
		self,
		token: str,
		leeway: timedelta = timedelta(seconds=8)
	) -> dict[str, Any] | None:
		try:
			return self.decode_raising(token, leeway)
		except jwt.PyJWTError:
			return None

	def decode_raising(
		self,
		token: str,
		leeway: timedelta = timedelta(seconds=8)
	) -> dict[str, Any]:
		return jwt.decode(
			token,
			self.public_key,
			algorithms=[self.algorithm],
			leeway=leeway,
		)

	