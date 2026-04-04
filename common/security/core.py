from copy import deepcopy
from uuid import UUID, uuid4
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt

from .dto import TokenType

class JWTHandler:
	def __init__(self, secret_key: str, algorithm: str = "HS256"):
		self.secret_key = secret_key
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

		return jwt.encode(payload_, self.secret_key, algorithm=self.algorithm)

	def decode(
		self, 
		token: str, 
		leeway: timedelta = timedelta(seconds=8)
	) -> dict[str, Any] | None:
		try:
			payload = jwt.decode(
				token, 
				self.secret_key, 
				algorithms=[self.algorithm], 
				leeway=leeway
			)
			return payload
		
		except jwt.PyJWTError:
			return None

	