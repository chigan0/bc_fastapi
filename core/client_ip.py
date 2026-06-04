from contextvars import ContextVar, Token

from fastapi import Request
from pydantic import BaseModel


class ClientIP(BaseModel):
    cf_connecting_ip: str | None = None
    x_real_ip: str | None = None
    x_forwarded_for: str | None = None
    direct: str | None = None

    @property
    def resolved(self) -> str:
        forwarded_first = (self.x_forwarded_for or "").split(",")[0].strip() or None
        return (
            self.cf_connecting_ip
            or self.x_real_ip
            or forwarded_first
            or self.direct
            or "unknown"
        )


def extract_client_ip(request: Request) -> ClientIP:
    return ClientIP(
        cf_connecting_ip=request.headers.get("CF-Connecting-IP"),
        x_real_ip=request.headers.get("X-Real-IP"),
        x_forwarded_for=request.headers.get("X-Forwarded-For"),
        direct=request.client.host if request.client else None,
    )


_client_ip_ctx: ContextVar[ClientIP] = ContextVar("client_ip", default=ClientIP())


def set_client_ip(request: Request) -> Token:
    return _client_ip_ctx.set(extract_client_ip(request))


def get_client_ip() -> ClientIP:
    return _client_ip_ctx.get()
