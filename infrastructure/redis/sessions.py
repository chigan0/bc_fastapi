import json
from datetime import datetime
from typing import Generic, Type, TypeVar
from zoneinfo import ZoneInfo

from pydantic import Field

from bc_fastapi.common.base_dto import BaseDtoApi
from bc_fastapi.core.client_ip import get_client_ip
from .client import RedisClient


class SessionData(BaseDtoApi):
	session_id: str
	created_at: int = 0
	ip: str = Field(default_factory=lambda: get_client_ip().resolved)

	def created_in(self, tz: ZoneInfo) -> datetime:
		return datetime.fromtimestamp(self.created_at, tz=tz)


T = TypeVar("T", bound=SessionData)


class SessionManager(Generic[T]):
	def __init__(self, redis: RedisClient, model: Type[T], prefix: str, limit: int = 5) -> None:
		self._redis = redis
		self._model = model
		self._prefix = prefix
		self._limit = limit

	def _index_key(self, key: str) -> str:
		return f"{self._prefix}:sessions:{key}"

	def _session_key(self, session_id: str) -> str:
		return f"{self._prefix}:session:{session_id}"

	async def _sync(self, key: str) -> list[str]:
		"""Return live session_ids, removing expired ones from the ZSET."""
		redis = self._redis()
		index_key = self._index_key(key)

		session_ids: list[str] = [
			sid.decode() if isinstance(sid, bytes) else sid
			for sid in await redis.zrange(index_key, 0, -1)
		]

		if not session_ids:
			return []

		values = await redis.mget(*[self._session_key(sid) for sid in session_ids])

		dead = [sid for sid, val in zip(session_ids, values) if val is None]
		if dead:
			await redis.zrem(index_key, *dead)

		return [sid for sid, val in zip(session_ids, values) if val is not None]

	async def add(self, key: str, data: T, ttl: int) -> None:
		redis = self._redis()
		index_key = self._index_key(key)

		live = await self._sync(key)

		now = int(datetime.now(tz=ZoneInfo("UTC")).timestamp())
		data = data.model_copy(update={"created_at": now})

		async with redis.pipeline(transaction=False) as pipe:
			if len(live) >= self._limit:
				oldest = live[0]
				pipe.zrem(index_key, oldest)
				pipe.delete(self._session_key(oldest))
			pipe.zadd(index_key, {data.session_id: now})
			pipe.set(self._session_key(data.session_id), data.model_dump_json(), ex=ttl)
			await pipe.execute()

	async def get(self, session_id: str) -> T | None:
		redis = self._redis()
		raw = await redis.get(self._session_key(session_id))
		if raw is None:
			return None
		return self._model(**json.loads(raw))

	async def all(self, key: str) -> list[T]:
		redis = self._redis()
		live = await self._sync(key)
		if not live:
			return []

		values = await redis.mget(*[self._session_key(sid) for sid in live])
		return [self._model(**json.loads(val)) for val in values if val is not None]

	async def remove(self, key: str, session_id: str) -> None:
		redis = self._redis()
		await redis.zrem(self._index_key(key), session_id)
		await redis.delete(self._session_key(session_id))

	async def count(self, key: str) -> int:
		return len(await self._sync(key))
