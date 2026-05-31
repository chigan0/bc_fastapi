import json
import secrets
import time
from typing import Any

import bc_fastapi.infrastructure.redis as _redis_module
from bc_fastapi.core.enums import RegistryMode


class CodeRegistry:
	"""One-time codes with TTL."""

	def __init__(self, ttl: int = 60, prefix: str = "code", mode: RegistryMode = RegistryMode.FALLBACK):
		self.ttl = ttl
		self._prefix = prefix
		self._mode = mode
		self._codes: dict[str, tuple[float, Any]] = {}

	def _key(self, code: str) -> str:
		return f"{self._prefix}:{code}"

	def _redis(self):
		return _redis_module._redis

	def _require_redis(self, redis: Any) -> Any:
		if redis is None:
			raise RuntimeError("CodeRegistry requires Redis but it is not initialized")
		return redis

	async def issue(self, payload: Any = None, *, nbytes: int = 32) -> str:
		code = secrets.token_urlsafe(nbytes)
		redis = self._redis()

		if self._mode is RegistryMode.REDIS_REQUIRED:
			redis = self._require_redis(redis)
			await redis.set(self._key(code), json.dumps(payload), ex=self.ttl)
		elif redis is not None:
			await redis.set(self._key(code), json.dumps(payload), ex=self.ttl)
		else:
			self._cleanup()
			self._codes[code] = (time.time(), payload)

		return code

	async def consume(self, code: str) -> Any | None:
		redis = self._redis()

		if self._mode is RegistryMode.REDIS_REQUIRED:
			redis = self._require_redis(redis)
			raw = await redis.getdel(self._key(code))
			if raw is None:
				return None
			return json.loads(raw)

		if redis is not None:
			raw = await redis.getdel(self._key(code))
			if raw is None:
				return None
			return json.loads(raw)

		entry = self._codes.pop(code, None)
		if entry is None:
			return None

		created_at, payload = entry
		if time.time() - created_at > self.ttl:
			return None

		return payload

	def _cleanup(self):
		now = time.time()
		self._codes = {
			c: e for c, e in self._codes.items()
			if now - e[0] < self.ttl
		}
