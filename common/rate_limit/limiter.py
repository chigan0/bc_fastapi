from fastapi import Depends, Request, HTTPException
from redis.asyncio import Redis

from bc_fastapi.infrastructure.redis import get_redis
from .base import _get_ip, sliding_window


def rate_limit(*, times: int, seconds: int):
    async def _dep(request: Request, redis: Redis = Depends(get_redis)):
        ip = _get_ip(request)
        key = f"rl:rps:{ip}:{request.url.path}"
        allowed = await sliding_window(redis, key, times, seconds)
        if not allowed:
            raise HTTPException(status_code=429, detail="Too many requests")

    return Depends(_dep)
