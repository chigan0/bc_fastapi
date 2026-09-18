from starlette.requests import Request

from bc_fastapi.common.rate_limit.base import _get_ip


def _make_request(
	headers: dict[str, str] | None = None, client_host: str = "127.0.0.1"
) -> Request:
	raw_headers = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
	scope = {
		"type": "http",
		"method": "GET",
		"path": "/",
		"headers": raw_headers,
		"client": (client_host, 12345),
	}
	return Request(scope)


class TestGetIp:
	def test_uses_client_host_when_no_forwarded_header(self):
		request = _make_request(client_host="10.0.0.5")
		assert _get_ip(request) == "10.0.0.5"

	def test_uses_forwarded_ip_when_present(self):
		request = _make_request({"X-Forwarded-For": "1.2.3.4"})
		assert _get_ip(request) == "1.2.3.4"

	def test_uses_first_of_multiple_forwarded_ips(self):
		request = _make_request({"X-Forwarded-For": "1.2.3.4, 5.6.7.8, 9.10.11.12"})
		assert _get_ip(request) == "1.2.3.4"

	def test_strips_whitespace_around_first_ip(self):
		request = _make_request({"X-Forwarded-For": "  1.2.3.4  ,5.6.7.8"})
		assert _get_ip(request) == "1.2.3.4"

	def test_empty_forwarded_header_falls_back_to_client_host(self):
		# "if forwarded:" — пустая строка falsy, значит явно проверяем этот путь отдельно.
		request = _make_request({"X-Forwarded-For": ""}, client_host="10.0.0.9")
		assert _get_ip(request) == "10.0.0.9"
