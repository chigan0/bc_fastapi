from typing import TypeVar, Type, Optional

import httpx

from bc_fastapi.core.debug import debug_print

T = TypeVar("T")

class HttpClient:
	def __init__(self, base_url: str, /, *, timeout: float | int = httpx.Timeout(timeout=10.0)):
		self.base_url = base_url
		self.timeout = timeout
  
	@staticmethod
	def _clean(d: Optional[dict]) -> Optional[dict]:
		if not d:
			return d
		return {k: v for k, v in d.items() if v not in (None, "", [], {})}

	async def request(
     	self,
    	method: str,
     	path: str,
		*,
		response_model: Optional[Type[T]] = None,
		params: Optional[dict] = None,
		json: Optional[dict] = None,
		raw: bool = False,
    	**kwargs
    ) -> T | dict | httpx.Response:
		url = path if path.startswith("http") else f"{self.base_url}{path}"
		params = self._clean(params)
		json = self._clean(json)

		try:
			async with httpx.AsyncClient(timeout=self.timeout) as client:
				r = await client.request(method, url, params=params, json=json, **kwargs)
				debug_print(str(r.request.url), label="HTTP Request")
				r.raise_for_status()

				if raw:
					return r

				if not r.content:
					return None

				data = r.json()

				if response_model:
					return response_model(**data)

				return data

		except httpx.HTTPStatusError as exc:
			raise RuntimeError(
				f"External API error {exc.response.status_code}: {exc.response.text[:500]}"
			) from exc
		except Exception as exc:
			raise RuntimeError(f"External API error: {url}") from exc

	async def get(self, path: str, /, query: Optional[dict] = None, response_model: Optional[Type[T]] = None, **kwargs) -> T:
		return await self.request("GET", path, response_model=response_model, params=query, **kwargs)

	async def post(self, path: str, /, json: Optional[dict] = None, response_model: Optional[Type[T]] = None, **kwargs) -> T:
		return await self.request("POST", path, response_model=response_model, json=json, **kwargs)