import urllib.parse
import secrets
import time

from bc_fastapi.infrastructure.http.base import HttpClient
from bc_fastapi.infrastructure.code_registry import CodeRegistry
from .token_cache.base import TokenCache
from .token_cache.file import FileTokenCache
from .enums import MailBodyType

STATE_TTL = 300
GRAPH_API_URL = "https://graph.microsoft.com/v1.0"


class EntraIDClient(HttpClient):
	def __init__(
		self,
		client_id: str,
		client_secret: str,
		tenant_id: str,
		redirect_uri: str = "",
		cache: TokenCache | None = None,
		state_registry: CodeRegistry | None = None,
	):
		self.client_id = client_id
		self.client_secret = client_secret
		self.tenant_id = tenant_id
		self.redirect_uri = redirect_uri
		self._cache = cache or FileTokenCache()
		self._cache_key = f"{client_id}:{tenant_id}"
		self._state_registry = state_registry
		self._states: dict[str, float] = {}
 
		super().__init__(f"https://login.microsoftonline.com/common/oauth2/v2.0")

	# --- Token (Client Credentials) ---

	async def get_access_token(self) -> str:
		cached = await self._cache.get(self._cache_key)
		if cached:
			return cached

		data = await self.post("/token", data={
			"client_id": self.client_id,
			"client_secret": self.client_secret,
			"grant_type": "client_credentials",
			"scope": "https://graph.microsoft.com/.default",
		})

		token: str = data["access_token"]
		ttl: int = data.get("expires_in", 3600) - 60
		await self._cache.set(self._cache_key, token, ttl)

		return token

	# --- Authorization Code flow ---

	@property
	def authorize_url(self) -> str:
		return f"{self.base_url}/authorize"

	async def get_authorization_url(self, state: str | None = None) -> str:
		if self._state_registry:
			state = await self._state_registry.issue(payload=True)
		else:
			state = state or secrets.token_urlsafe(32)
			self._cleanup_states()
			self._states[state] = time.time()

		params = {
			"client_id": self.client_id,
			"response_type": "code",
			"redirect_uri": self.redirect_uri,
			"response_mode": "query",
			"scope": "https://graph.microsoft.com/User.Read openid profile email offline_access",
			"state": state,
			"prompt": "select_account"
		}

		return f"{self.authorize_url}?{urllib.parse.urlencode(params)}"

	def _cleanup_states(self):
		now = time.time()
		self._states = {s: t for s, t in self._states.items() if now - t < STATE_TTL}

	async def consume_state(self, state: str) -> bool:
		if self._state_registry:
			return await self._state_registry.consume(state) is not None

		if state in self._states and time.time() - self._states[state] < STATE_TTL:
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

	# --- Mail ---

	async def send_mail(
		self,
		sender: str,
		to: list[str],
		subject: str,
		body: str,
		content_type: MailBodyType = MailBodyType.HTML,
	) -> None:
		token = await self.get_access_token()
		await self.post(
			f"{GRAPH_API_URL}/users/{sender}/sendMail",
			json={
				"message": {
					"subject": subject,
					"body": {"contentType": content_type, "content": body},
					"toRecipients": [{"emailAddress": {"address": r}} for r in to],
				},
				"saveToSentItems": True,
			},
			headers={"Authorization": f"Bearer {token}"},
		)

	# --- Graph API ---

	async def get_profile(self, access_token: str) -> dict:
		return await self.get(
			f"{GRAPH_API_URL}/me",
			headers={"Authorization": f"Bearer {access_token}"},
		)

	async def get_user_by_id(self, user_id: str) -> dict:
		token = await self.get_access_token()
		return await self.get(
			f"{GRAPH_API_URL}/users/{user_id}",
			headers={"Authorization": f"Bearer {token}"},
		)

	async def get_user_photo_by_id(self, user_id: str) -> tuple[bytes, str] | None:
		try:
			token = await self.get_access_token()
			r = await self.request(
				"GET",
				f"{GRAPH_API_URL}/users/{user_id}/photo/$value",
				headers={"Authorization": f"Bearer {token}"},
				raw=True,
			)
			return r.content, r.headers.get("content-type", "image/jpeg")
		except RuntimeError:
			return None

	async def get_photo(self, access_token: str) -> tuple[bytes, str] | None:
		try:
			r = await self.request(
				"GET",
				f"{GRAPH_API_URL}/me/photo/$value",
				headers={"Authorization": f"Bearer {access_token}"},
				raw=True,
			)
			return r.content, r.headers.get("content-type", "image/jpeg")
		
		except RuntimeError:
			return None
