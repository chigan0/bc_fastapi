from typing import Callable, Awaitable, TypeVar

from redis.asyncio import Redis
from redis.asyncio.connection import BlockingConnectionPool, ConnectionPool

from ...core.debug import debug_print

T = TypeVar("T")


class RedisClient:
	def __init__(self) -> None:
		self._redis: Redis | None = None

	async def init(self, url: str, blocking: bool = True, **kwargs) -> None:
		if blocking:
			# BlockingConnectionPool не совместим с health_check_interval —
			# периодический пинг падает с AttributeError если transport уже закрыт
			kwargs.pop("health_check_interval", None)
			pool_cls = BlockingConnectionPool
		else:
			pool_cls = ConnectionPool
		pool = pool_cls.from_url(url, decode_responses=False, **kwargs)
		self._redis = Redis(connection_pool=pool)
		debug_print(label=f"REDIS - {url} status: {await self._redis.ping()}")

	async def close(self) -> None:
		if self._redis:
			await self._redis.aclose()
			self._redis = None

	def __call__(self) -> Redis:
		if self._redis is None:
			raise RuntimeError("Redis is not initialized.")
		return self._redis

	async def get_or(
		self,
		key: str,
		fetch: Callable[[], Awaitable[T]],
		ttl: int | None = None,
	) -> T:
		redis = self()
		raw = await redis.get(key)

		if raw is not None:
			return raw.decode() if isinstance(raw, bytes) else raw  # type: ignore[return-value]

		value = await fetch()

		if ttl is not None:
			await redis.set(key, value, ex=ttl)  # type: ignore[arg-type]
		else:
			await redis.set(key, value)  # type: ignore[arg-type]

		return value


# default instance — backward compat
_default = RedisClient()

init_redis = _default.init
close_redis = _default.close
get_redis = _default.__call__
