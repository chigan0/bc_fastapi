import pytest
from fastapi import Request

from bc_fastapi.common.security.dto import TokenSource
from bc_fastapi.common.security.token_extractor import TokenExtractor


def _make_request(cookies: dict[str, str] | None = None) -> Request:
	headers = []
	if cookies:
		cookie_header = "; ".join(f"{k}={v}" for k, v in cookies.items())
		headers.append((b"cookie", cookie_header.encode()))
	scope = {
		"type": "http",
		"method": "GET",
		"path": "/",
		"headers": headers,
		"client": ("test", 123),
	}
	return Request(scope)


class TestTokenExtractor:
	def test_header_source_returns_authorization_header_as_is(self):
		extractor = TokenExtractor(source=TokenSource.HEADER)
		assert extractor(_make_request(), "my-token") == "my-token"

	def test_header_source_returns_none_when_no_header(self):
		extractor = TokenExtractor(source=TokenSource.HEADER)
		assert extractor(_make_request(), None) is None

	def test_cookie_source_reads_named_cookie(self):
		extractor = TokenExtractor(
			source=TokenSource.COOKIE, cookie_name="refreshToken"
		)
		request = _make_request(cookies={"refreshToken": "cookie-value"})
		assert extractor(request, None) == "cookie-value"

	def test_cookie_source_ignores_authorization_header_argument(self):
		# На COOKIE-режиме authorization_header вообще не используется —
		# даже если он передан, источником всё равно остаются cookies.
		extractor = TokenExtractor(
			source=TokenSource.COOKIE, cookie_name="refreshToken"
		)
		request = _make_request(cookies={"refreshToken": "cookie-value"})
		assert extractor(request, "header-value-should-be-ignored") == "cookie-value"

	def test_cookie_source_returns_none_when_cookie_missing(self):
		extractor = TokenExtractor(
			source=TokenSource.COOKIE, cookie_name="refreshToken"
		)
		assert extractor(_make_request(), None) is None

	def test_cookie_source_without_cookie_name_raises(self):
		extractor = TokenExtractor(source=TokenSource.COOKIE)
		with pytest.raises(RuntimeError, match="Cookie name must be provided"):
			extractor(_make_request(), None)

	def test_unrecognized_source_returns_none(self):
		# TokenSource — enum из двух значений, но рантайм не проверяет тип source —
		# это "невозможное по контракту" состояние, но код должен молча вернуть None,
		# а не упасть.
		extractor = TokenExtractor(source="something_else")
		assert extractor(_make_request(), "irrelevant") is None
