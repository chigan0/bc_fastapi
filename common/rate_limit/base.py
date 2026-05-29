import time
import uuid

from fastapi import Request
from redis.asyncio import Redis


def _get_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host


async def sliding_window(redis: Redis, key: str, times: int, seconds: int) -> bool:
    try:
        now = time.time()
        member = f"{now}:{uuid.uuid4().hex}"

        async with redis.pipeline(transaction=True) as pipe:
            pipe.zremrangebyscore(key, 0, now - seconds)
            pipe.zadd(key, {member: now})
            pipe.zcard(key)
            pipe.expire(key, seconds)
            results = await pipe.execute()

        return results[2] <= times
    except Exception:
        return True  # fail open: Redis недоступен — пропускаем запрос
