import time
from datetime import timedelta
from uuid import uuid4

import jwt
import pytest

from bc_fastapi.common.security.core import JWTHandler
from bc_fastapi.common.security.dto import TokenType
from .conftest import generate_ec_keypair

# фикстура keypair — в tests/common/security/conftest.py


@pytest.fixture
def handler(keypair) -> JWTHandler:
	private_pem, public_pem = keypair
	return JWTHandler(public_key=public_pem, private_key=private_pem)


@pytest.fixture
def public_only_handler(keypair) -> JWTHandler:
	_, public_pem = keypair
	return JWTHandler(public_key=public_pem)  # без private_key — только decode


class TestUnixTime:
	def test_returns_current_time_by_default(self):
		before = int(time.time())
		result = JWTHandler.unix_time()
		after = int(time.time())
		assert before <= result <= after + 1

	def test_applies_positive_delta(self):
		now = JWTHandler.unix_time()
		future = JWTHandler.unix_time(timedelta(seconds=100))
		assert future - now == pytest.approx(100, abs=1)

	def test_applies_negative_delta(self):
		now = JWTHandler.unix_time()
		past = JWTHandler.unix_time(timedelta(seconds=-100))
		assert now - past == pytest.approx(100, abs=1)


class TestEncode:
	def test_basic_payload_fields(self, handler):
		token = handler.encode("user-1", {})
		decoded = handler.decode_raising(token)

		assert decoded["sub"] == "user-1"
		assert decoded["token_type"] == TokenType.ACCESS
		assert "jti" in decoded
		assert "exp" in decoded
		assert "iat" in decoded

	def test_uuid_sub_is_stringified(self, handler):
		sub = uuid4()
		token = handler.encode(sub, {})
		decoded = handler.decode_raising(token)
		assert decoded["sub"] == str(sub)

	def test_jti_false_omits_jti(self, handler):
		token = handler.encode("user-1", {}, jti=False)
		decoded = handler.decode_raising(token)
		assert "jti" not in decoded

	def test_iat_false_omits_iat(self, handler):
		token = handler.encode("user-1", {}, iat=False)
		decoded = handler.decode_raising(token)
		assert "iat" not in decoded

	def test_custom_token_type(self, handler):
		token = handler.encode("user-1", {}, token_type=TokenType.REFRESH)
		decoded = handler.decode_raising(token)
		assert decoded["token_type"] == TokenType.REFRESH

	def test_custom_payload_fields_included(self, handler):
		token = handler.encode(
			"user-1", {"permissions": ["tenant:*"], "is_superuser": True}
		)
		decoded = handler.decode_raising(token)
		assert decoded["permissions"] == ["tenant:*"]
		assert decoded["is_superuser"] is True

	def test_auto_payload_overrides_caller_payload(self, handler):
		# sub/token_type/jti/exp/iat в auto_payload перезаписывают одноимённые ключи payload.
		token = handler.encode(
			"real-sub", {"sub": "fake-sub", "token_type": "fake-type"}
		)
		decoded = handler.decode_raising(token)
		assert decoded["sub"] == "real-sub"
		assert decoded["token_type"] == TokenType.ACCESS

	def test_caller_payload_dict_is_not_mutated(self, handler):
		# deepcopy() защищает именно от этого: sub/jti/exp/iat не должны просочиться
		# обратно в словарь, который передал вызывающий.
		payload = {"custom": "value"}
		handler.encode("user-1", payload)
		assert payload == {"custom": "value"}

	def test_custom_expires_delta(self, handler):
		token = handler.encode("user-1", {}, expires_delta=timedelta(minutes=30))
		decoded = handler.decode_raising(token)
		expected_exp = JWTHandler.unix_time(timedelta(minutes=30))
		assert decoded["exp"] == pytest.approx(expected_exp, abs=2)

	def test_raises_without_private_key(self, public_only_handler):
		with pytest.raises(RuntimeError, match="Private key is not set"):
			public_only_handler.encode("user-1", {})


class TestDecode:
	def test_valid_token_returns_payload(self, handler):
		token = handler.encode("user-1", {})
		result = handler.decode(token)
		assert result["sub"] == "user-1"

	def test_garbage_token_returns_none(self, handler):
		assert handler.decode("not-a-real-jwt") is None

	def test_expired_token_returns_none(self, handler):
		# Дефолтный leeway класса (8s) с запасом покрывает округление iat через
		# round() в unix_time(); exp просрочен на 100s — далеко за его пределами.
		token = handler.encode("user-1", {}, expires_delta=timedelta(seconds=-100))
		assert handler.decode(token) is None

	def test_wrong_public_key_returns_none(self, handler):
		_, other_public = generate_ec_keypair()
		wrong_handler = JWTHandler(public_key=other_public)
		token = handler.encode("user-1", {})
		assert wrong_handler.decode(token) is None


class TestDecodeRaising:
	def test_valid_token_returns_payload(self, handler):
		token = handler.encode("user-1", {})
		result = handler.decode_raising(token)
		assert result["sub"] == "user-1"

	def test_garbage_token_raises(self, handler):
		with pytest.raises(jwt.PyJWTError):
			handler.decode_raising("not-a-real-jwt")

	def test_expired_token_raises(self, handler):
		# Дефолтный leeway класса (8s) — exp просрочен на 100s, далеко за его пределами.
		token = handler.encode("user-1", {}, expires_delta=timedelta(seconds=-100))
		with pytest.raises(jwt.ExpiredSignatureError):
			handler.decode_raising(token)
