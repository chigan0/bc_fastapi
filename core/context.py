from contextvars import ContextVar, Token
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from bc_fastapi.utils.common import utcnow

_request_base_url: ContextVar[str] = ContextVar("request_base_url", default="")
_client_timezone: ContextVar[str | None] = ContextVar("client_timezone", default=None)


def get_request_base_url() -> str:
	return _request_base_url.get()


def set_request_base_url(url: str) -> Token:
	return _request_base_url.set(url)


def set_client_timezone(tz_header: str | None) -> Token:
	return _client_timezone.set(tz_header)


def client_now() -> datetime:
	tz_name = _client_timezone.get()
	if not tz_name:
		return utcnow()
	try:
		return utcnow(ZoneInfo(tz_name))
	except ZoneInfoNotFoundError:
		return utcnow()
