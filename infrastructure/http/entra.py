import urllib.parse
import secrets
import time

from .base import HttpClient

STATE_TTL = 300  # 5 минут


class EntraIDClient(HttpClient):
	_states: dict[str, float] = {}

	def __init__(self, client_id: str, client_secret: str, tenant_id: str, redirect_uri: str):
		self.client_id = client_id
		self.client_secret = client_secret
		self.tenant_id = tenant_id
		self.redirect_uri = redirect_uri

		super().__init__(f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0")

	@property
	def authorize_url(self) -> str:
		return f"{self.base_url}/authorize"

	@property
	def token_url(self) -> str:
		return f"{self.base_url}/token"

	def get_authorization_url(self, state: str | None = None) -> str:
		if state is None:
			state = secrets.token_urlsafe(32)

		self._cleanup_states()
		self._states[state] = time.time()

		params = {
			"client_id": self.client_id,
			"response_type": "code",
			"redirect_uri": self.redirect_uri,
			"response_mode": "query",
			"scope": "https://graph.microsoft.com/User.Read openid profile email offline_access",
			"state": state,
		}

		query_string = urllib.parse.urlencode(params)
		
		return f"{self.authorize_url}?{query_string}"

	def _cleanup_states(self):
		now = time.time()
		self._states = {s: t for s, t in self._states.items() if now - t < STATE_TTL}

	def validate_state(self, state: str) -> bool:
		return state in self._states and time.time() - self._states[state] < STATE_TTL

	def consume_state(self, state: str) -> bool:
		if self.validate_state(state):
			del self._states[state]
			return True

		self._states.pop(state, None)
		return False

	async def exchange_code(self, code: str) -> dict:
		return await self.post("/token", data={
			"client_id": self.client_id,
			"client_secret": self.client_secret,
			"code": code,
			"redirect_uri": self.redirect_uri,
			"grant_type": "authorization_code",
			"scope": "https://graph.microsoft.com/User.Read openid profile email offline_access",
		})

	async def get_profile(self, access_token: str) -> dict:
		return await self.get(
			"https://graph.microsoft.com/v1.0/me",
			headers={"Authorization": f"Bearer {access_token}"},
		)

	async def get_photo(self, access_token: str) -> tuple[bytes, str] | None:
		try:
			r = await self.request(
				"GET",
				"https://graph.microsoft.com/v1.0/me/photo/$value",
				headers={"Authorization": f"Bearer {access_token}"},
				raw=True,
			)
			content_type = r.headers.get("content-type", "image/jpeg")
			return r.content, content_type
		
		except RuntimeError:
			return None
