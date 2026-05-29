from dataclasses import dataclass

from fastapi import Request, HTTPException
from fastapi.responses import Response
from fastapi.routing import APIRoute
from redis.asyncio import Redis

from bc_fastapi.infrastructure.redis import get_redis
from .base import _get_ip, sliding_window


async def _record_hit(redis: Redis, ip: str, path: str, status: int, configs: list) -> None:
    for cfg in configs:
        if cfg.status == status:
            count_key = f"rl:sb_count:{cfg.status}:{ip}:{path}"
            try:
                allowed = await sliding_window(redis, count_key, cfg.times - 1, cfg.block_seconds)
                if not allowed:
                    block_key = f"rl:sb_block:{cfg.status}:{ip}:{path}"
                    await redis.set(block_key, 1, ex=cfg.block_seconds)
            except Exception:
                pass  # fail open


@dataclass
class StatusBlockConfig:
    status: int
    times: int
    block_seconds: int


class StatusBlockRoute(APIRoute):
    _configs: list[StatusBlockConfig] = []

    def get_route_handler(self):
        original = super().get_route_handler()
        configs = self._configs

        async def handler(request: Request) -> Response:
            redis = get_redis()
            ip = _get_ip(request)

            try:
                for cfg in configs:
                    block_key = f"rl:sb_block:{cfg.status}:{ip}:{request.url.path}"
                    if await redis.exists(block_key):
                        await redis.expire(block_key, cfg.block_seconds)
                        raise HTTPException(status_code=403, detail="Access temporarily restricted")
            except HTTPException:
                raise
            except Exception:
                pass  # fail open

            try:
                response: Response = await original(request)
                status = response.status_code
            except HTTPException as exc:
                status = exc.status_code
                await _record_hit(redis, ip, request.url.path, status, configs)
                raise

            await _record_hit(redis, ip, request.url.path, status, configs)
            return response

        return handler


def make_status_block_route(configs: list[StatusBlockConfig]) -> type[StatusBlockRoute]:
    class _Route(StatusBlockRoute):
        _configs = configs

    return _Route
