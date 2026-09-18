import base64

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from bc_fastapi.common.security import jwks as jwks_module
from bc_fastapi.common.security.jwks import (
	_b64url_to_int,
	jwk_to_pem,
	fetch_public_key_pem,
)


def _encode_b64url_unpadded(n: int, length: int) -> str:
	return base64.urlsafe_b64encode(n.to_bytes(length, "big")).rstrip(b"=").decode()


def _jwk_from_public_key(public_key, coord_len: int = 32) -> dict:
	numbers = public_key.public_numbers()
	return {
		"kty": "EC",
		"crv": "P-256",
		"x": _encode_b64url_unpadded(numbers.x, coord_len),
		"y": _encode_b64url_unpadded(numbers.y, coord_len),
	}


def _public_key_pem(public_key) -> str:
	return public_key.public_bytes(
		serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
	).decode()


class TestB64UrlToInt:
	def test_round_trip_len_mod_4_is_2(self):
		# 1 байт -> unpadded base64 длиной 2 (len % 4 == 2, нужно "==")
		value = 0xAB
		assert _b64url_to_int(_encode_b64url_unpadded(value, 1)) == value

	def test_round_trip_len_mod_4_is_3(self):
		# 2 байта -> unpadded длина 3 (len % 4 == 3, нужно "=")
		value = 0xABCD
		assert _b64url_to_int(_encode_b64url_unpadded(value, 2)) == value

	def test_round_trip_len_mod_4_is_0(self):
		# 3 байта -> unpadded длина 4, паддинг формально не нужен, но код всё
		# равно добавит 4 лишних "=" — проверяем, что base64 это терпит.
		value = 0x010203
		assert _b64url_to_int(_encode_b64url_unpadded(value, 3)) == value

	def test_zero_value(self):
		assert _b64url_to_int(_encode_b64url_unpadded(0, 1)) == 0

	def test_real_p256_coordinate_size(self):
		# Реальные x/y координаты P-256 — 32 байта.
		value = int.from_bytes(bytes(range(1, 33)), "big")
		assert _b64url_to_int(_encode_b64url_unpadded(value, 32)) == value


class TestJwkToPem:
	def test_round_trip_matches_original_public_key_pem(self):
		private_key = ec.generate_private_key(ec.SECP256R1())
		public_key = private_key.public_key()

		result = jwk_to_pem(_jwk_from_public_key(public_key))

		assert result == _public_key_pem(public_key)

	def test_different_keys_produce_different_pem(self):
		key_a = ec.generate_private_key(ec.SECP256R1()).public_key()
		key_b = ec.generate_private_key(ec.SECP256R1()).public_key()

		pem_a = jwk_to_pem(_jwk_from_public_key(key_a))
		pem_b = jwk_to_pem(_jwk_from_public_key(key_b))

		assert pem_a != pem_b


_real_async_client = (
	httpx.AsyncClient
)  # ссылка ДО патча — jwks_module.httpx это тот же модуль httpx,
# патч бьёт по нему глобально, и вызов httpx.AsyncClient() внутри фабрики уйдёт в рекурсию сам на себя.


def _mock_async_client_factory(handler):
	def _factory(*args, **kwargs):
		# Игнорируем timeout=10 и подобные kwargs — код зовёт AsyncClient(timeout=10),
		# нам нужно подменить только транспорт, не сигнатуру вызова.
		return _real_async_client(transport=httpx.MockTransport(handler))

	return _factory


class TestFetchPublicKeyPem:
	async def test_returns_pem_for_key_matching_alg(self, monkeypatch):
		public_key = ec.generate_private_key(ec.SECP256R1()).public_key()
		jwk = _jwk_from_public_key(public_key)
		jwk["alg"] = "ES256"

		def handler(request: httpx.Request) -> httpx.Response:
			return httpx.Response(200, json={"keys": [jwk]})

		monkeypatch.setattr(
			jwks_module.httpx, "AsyncClient", _mock_async_client_factory(handler)
		)

		result = await fetch_public_key_pem("https://example.com/jwks.json")
		assert result == _public_key_pem(public_key)

	async def test_matches_ec_key_without_alg_field(self, monkeypatch):
		public_key = ec.generate_private_key(ec.SECP256R1()).public_key()
		jwk = _jwk_from_public_key(public_key)  # без "alg", но kty=EC

		def handler(request: httpx.Request) -> httpx.Response:
			return httpx.Response(200, json={"keys": [jwk]})

		monkeypatch.setattr(
			jwks_module.httpx, "AsyncClient", _mock_async_client_factory(handler)
		)

		result = await fetch_public_key_pem("https://example.com/jwks.json")
		assert result == _public_key_pem(public_key)

	async def test_skips_non_matching_alg_and_picks_next(self, monkeypatch):
		wrong_key = ec.generate_private_key(ec.SECP256R1()).public_key()
		right_key = ec.generate_private_key(ec.SECP256R1()).public_key()

		wrong_jwk = _jwk_from_public_key(wrong_key)
		wrong_jwk["alg"] = "RS256"
		right_jwk = _jwk_from_public_key(right_key)
		right_jwk["alg"] = "ES256"

		def handler(request: httpx.Request) -> httpx.Response:
			return httpx.Response(200, json={"keys": [wrong_jwk, right_jwk]})

		monkeypatch.setattr(
			jwks_module.httpx, "AsyncClient", _mock_async_client_factory(handler)
		)

		result = await fetch_public_key_pem("https://example.com/jwks.json")
		assert result == _public_key_pem(right_key)

	async def test_raises_when_no_suitable_key(self, monkeypatch):
		wrong_key = ec.generate_private_key(ec.SECP256R1()).public_key()
		wrong_jwk = _jwk_from_public_key(wrong_key)
		wrong_jwk["alg"] = "RS256"

		def handler(request: httpx.Request) -> httpx.Response:
			return httpx.Response(200, json={"keys": [wrong_jwk]})

		monkeypatch.setattr(
			jwks_module.httpx, "AsyncClient", _mock_async_client_factory(handler)
		)

		with pytest.raises(RuntimeError, match="No suitable ES256 key"):
			await fetch_public_key_pem("https://example.com/jwks.json")

	async def test_raises_on_empty_keys_list(self, monkeypatch):
		def handler(request: httpx.Request) -> httpx.Response:
			return httpx.Response(200, json={"keys": []})

		monkeypatch.setattr(
			jwks_module.httpx, "AsyncClient", _mock_async_client_factory(handler)
		)

		with pytest.raises(RuntimeError, match="No suitable ES256 key"):
			await fetch_public_key_pem("https://example.com/jwks.json")

	async def test_raises_on_http_error_status(self, monkeypatch):
		def handler(request: httpx.Request) -> httpx.Response:
			return httpx.Response(500)

		monkeypatch.setattr(
			jwks_module.httpx, "AsyncClient", _mock_async_client_factory(handler)
		)

		with pytest.raises(httpx.HTTPStatusError):
			await fetch_public_key_pem("https://example.com/jwks.json")

	async def test_custom_alg_is_respected(self, monkeypatch):
		public_key = ec.generate_private_key(ec.SECP256R1()).public_key()
		jwk = _jwk_from_public_key(public_key)
		jwk["alg"] = "ES384"

		def handler(request: httpx.Request) -> httpx.Response:
			return httpx.Response(200, json={"keys": [jwk]})

		monkeypatch.setattr(
			jwks_module.httpx, "AsyncClient", _mock_async_client_factory(handler)
		)

		result = await fetch_public_key_pem(
			"https://example.com/jwks.json", alg="ES384"
		)
		assert result == _public_key_pem(public_key)
