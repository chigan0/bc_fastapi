from fastapi.security import OAuth2PasswordBearer
from typing import Optional
from fastapi import Request

from .dto import TokenSource

class TokenExtractor:
	oauth2_scheme: Optional[OAuth2PasswordBearer] = OAuth2PasswordBearer(
		tokenUrl="api/v1/auth/login", 
		auto_error=False
	)
	
	def __init__(self, source: TokenSource, cookie_name: Optional[str] = None):
		self.source = source
		self.cookie_name = cookie_name

	def __call__(self, request: Request, authorization_header: Optional[str] = None) -> Optional[str]:
		if self.source == TokenSource.HEADER:
			return authorization_header

		elif self.source == TokenSource.COOKIE:
			if not self.cookie_name:
				raise RuntimeError("Cookie name must be provided for cookie token extraction.")

			return request.cookies.get(self.cookie_name)
