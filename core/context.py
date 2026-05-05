from contextvars import ContextVar, Token

_request_base_url: ContextVar[str] = ContextVar("request_base_url", default="")


def get_request_base_url() -> str:
	return _request_base_url.get()


def set_request_base_url(url: str) -> Token:
	return _request_base_url.set(url)
