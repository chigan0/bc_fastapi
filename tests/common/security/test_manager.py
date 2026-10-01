from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException, Request

import bc_fastapi.common.security.manager as manager_module
from bc_fastapi.common.security.context import current_token
from bc_fastapi.common.security.core import JWTHandler
from bc_fastapi.common.security.dto import TokenSource, TokenType
from bc_fastapi.common.security.manager import AuthManager, JWTValidator
from bc_fastapi.common.security.token_extractor import TokenExtractor
from .conftest import generate_ec_keypair


@pytest.fixture(autouse=True)
def reset_auth_manager_singleton():
	"""AuthManager — process-wide singleton (__new__ кэширует _instance), нужен
	чистый экземпляр в каждом тесте, иначе состояние одного теста течёт в другой.

	После теста возвращаем ИСХОДНЫЙ экземпляр, а не None: в общем прогоне
	(bc_fastapi/tests + тесты приложения) приложение уже держит свой
	инициализированный синглтон, и обнулённый _instance подменял его
	недоинициализированным — логин в e2e падал с AttributeError."""
	original = AuthManager._instance
	AuthManager._instance = None
	yield
	AuthManager._instance = original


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


class TestSingleton:
	def test_returns_same_instance(self):
		assert AuthManager() is AuthManager()

	def test_reinit_after_init_app_does_not_reset_state(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		again = AuthManager()
		assert again is manager
		assert again.is_initialized is True
		assert again.jwt_handler is not None


class TestCheckInitialized:
	def test_raises_when_not_initialized(self):
		with pytest.raises(RuntimeError):
			AuthManager()._check_initialized()

	def test_does_not_raise_when_initialized(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)
		manager._check_initialized()  # не должно упасть


class TestInitApp:
	def test_sets_up_jwt_handler(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		result = manager.init_app(public_key=public_pem, private_key=private_pem)

		assert result is manager
		assert manager.is_initialized is True
		assert isinstance(manager.jwt_handler, JWTHandler)
		assert manager.jwt_handler.public_key == public_pem
		assert manager.jwt_handler.private_key == private_pem

	def test_custom_payload_loader_overrides_default(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		loader = lambda payload: {"custom": True}
		manager.init_app(
			public_key=public_pem, private_key=private_pem, payload_loader=loader
		)
		assert manager._payload_loader is loader

	def test_double_init_raises(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)
		with pytest.raises(RuntimeError, match="already been initialized"):
			manager.init_app(public_key=public_pem, private_key=private_pem)

	def test_stores_token_expirations(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(
			public_key=public_pem,
			private_key=private_pem,
			access_token_expire=timedelta(minutes=1),
			refresh_token_expire=timedelta(days=1),
		)
		assert manager._access_token_expire == timedelta(minutes=1)
		assert manager._refresh_token_expire == timedelta(days=1)


class TestInitFromJwks:
	async def test_sets_up_decode_only_handler(self, keypair, monkeypatch):
		_, public_pem = keypair

		async def fake_fetch(url, alg="ES256"):
			return public_pem

		monkeypatch.setattr(manager_module, "fetch_public_key_pem", fake_fetch)

		manager = AuthManager()
		result = await manager.init_from_jwks("https://example.com/jwks.json")

		assert result is manager
		assert manager.is_initialized is True
		assert manager.jwt_handler.public_key == public_pem
		assert manager.jwt_handler.private_key is None
		assert manager._jwks_url == "https://example.com/jwks.json"
		assert manager._last_jwks_fetch is not None

	async def test_double_init_raises(self, keypair, monkeypatch):
		private_pem, public_pem = keypair

		async def fake_fetch(url, alg="ES256"):
			return public_pem

		monkeypatch.setattr(manager_module, "fetch_public_key_pem", fake_fetch)

		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		with pytest.raises(RuntimeError, match="already been initialized"):
			await manager.init_from_jwks("https://example.com/jwks.json")


class TestTryRefreshJwks:
	async def test_returns_false_within_cooldown(self, keypair, monkeypatch):
		_, public_pem = keypair
		manager = AuthManager()
		manager.jwt_handler = JWTHandler(public_key=public_pem)
		manager._jwks_url = "https://example.com/jwks.json"
		manager._last_jwks_fetch = datetime.now(timezone.utc)  # только что

		called = False

		async def fake_fetch(url, alg="ES256"):
			nonlocal called
			called = True
			return public_pem

		monkeypatch.setattr(manager_module, "fetch_public_key_pem", fake_fetch)

		assert await manager._try_refresh_jwks() is False
		assert called is False

	async def test_refreshes_after_cooldown(self, keypair, monkeypatch):
		_, old_public = keypair
		_, new_public = generate_ec_keypair()

		manager = AuthManager()
		manager.jwt_handler = JWTHandler(public_key=old_public)
		manager._jwks_url = "https://example.com/jwks.json"
		manager._last_jwks_fetch = datetime.now(timezone.utc) - timedelta(
			minutes=10
		)  # вне cooldown (5 мин)

		async def fake_fetch(url, alg="ES256"):
			return new_public

		monkeypatch.setattr(manager_module, "fetch_public_key_pem", fake_fetch)

		assert await manager._try_refresh_jwks() is True
		assert manager.jwt_handler.public_key == new_public

	async def test_returns_false_on_fetch_failure(self, keypair, monkeypatch):
		_, public_pem = keypair
		manager = AuthManager()
		manager.jwt_handler = JWTHandler(public_key=public_pem)
		manager._jwks_url = "https://example.com/jwks.json"
		manager._last_jwks_fetch = None  # ни разу не фетчилось -> не в cooldown

		async def fake_fetch(url, alg="ES256"):
			raise RuntimeError("network down")

		monkeypatch.setattr(manager_module, "fetch_public_key_pem", fake_fetch)

		assert await manager._try_refresh_jwks() is False
		assert manager.jwt_handler.public_key == public_pem  # не поменялся


class TestValidateToken:
	def test_valid_access_token(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		token = manager.create_access_token(sub="user-1")
		payload = manager.validate_access_token(token)
		assert payload["sub"] == "user-1"

	def test_wrong_token_type_raises_401(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		token = manager.create_refresh_token(sub="user-1")
		with pytest.raises(HTTPException) as exc:
			manager.validate_access_token(token)
		assert exc.value.status_code == 401

	def test_garbage_token_raises_401(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		with pytest.raises(HTTPException) as exc:
			manager.validate_access_token("garbage")
		assert exc.value.status_code == 401

	def test_raises_when_not_initialized(self):
		with pytest.raises(RuntimeError):
			AuthManager().validate_access_token("whatever")

	def test_validate_refresh_token(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		token = manager.create_refresh_token(sub="user-1")
		assert manager.validate_refresh_token(token)["sub"] == "user-1"

	def test_validate_service_token(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		token = manager.create_service_token(sub="service-1")
		assert manager.validate_service_token(token)["sub"] == "service-1"


class TestValidatorProperties:
	def test_require_access_token_uses_header_source(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		validator = manager.require_access_token
		assert isinstance(validator, JWTValidator)
		assert validator.required_type == TokenType.ACCESS
		assert validator.token_extractor.source == TokenSource.HEADER

	def test_require_service_uses_header_source(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		validator = manager.require_service
		assert validator.required_type == TokenType.SERVICE
		assert validator.token_extractor.source == TokenSource.HEADER

	def test_require_refresh_uses_cookie_source(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		validator = manager.require_refresh
		assert validator.required_type == TokenType.REFRESH
		assert validator.token_extractor.source == TokenSource.COOKIE
		assert validator.token_extractor.cookie_name == "refreshToken"


class TestCreateTokens:
	def test_create_access_token_defaults(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(
			public_key=public_pem,
			private_key=private_pem,
			access_token_expire=timedelta(minutes=15),
		)

		token = manager.create_access_token(sub="user-1", role="admin")
		decoded = manager.jwt_handler.decode_raising(token)
		assert decoded["token_type"] == TokenType.ACCESS
		assert decoded["role"] == "admin"

	def test_create_access_token_custom_expires_delta_overrides_default(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(
			public_key=public_pem,
			private_key=private_pem,
			access_token_expire=timedelta(minutes=15),
		)

		token = manager.create_access_token(
			sub="user-1", expires_delta=timedelta(hours=1)
		)
		decoded = manager.jwt_handler.decode_raising(token)
		expected_exp = JWTHandler.unix_time(timedelta(hours=1))
		assert decoded["exp"] == pytest.approx(expected_exp, abs=2)

	def test_create_refresh_token(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(
			public_key=public_pem,
			private_key=private_pem,
			refresh_token_expire=timedelta(days=7),
		)

		token = manager.create_refresh_token(sub="user-1")
		decoded = manager.jwt_handler.decode_raising(token)
		assert decoded["token_type"] == TokenType.REFRESH

	def test_create_refresh_token_custom_expires_delta_overrides_default(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(
			public_key=public_pem,
			private_key=private_pem,
			refresh_token_expire=timedelta(days=7),
		)

		token = manager.create_refresh_token(
			sub="user-1", expires_delta=timedelta(days=30)
		)
		decoded = manager.jwt_handler.decode_raising(token)
		expected_exp = JWTHandler.unix_time(timedelta(days=30))
		assert decoded["exp"] == pytest.approx(expected_exp, abs=2)

	def test_create_service_token(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		token = manager.create_service_token(
			sub="service-1", scope="internal:users:read"
		)
		decoded = manager.jwt_handler.decode_raising(token)
		assert decoded["token_type"] == TokenType.SERVICE
		assert decoded["scope"] == "internal:users:read"

	def test_create_service_token_custom_expires_delta_overrides_default(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		token = manager.create_service_token(
			sub="service-1", expires_delta=timedelta(hours=2)
		)
		decoded = manager.jwt_handler.decode_raising(token)
		expected_exp = JWTHandler.unix_time(timedelta(hours=2))
		assert decoded["exp"] == pytest.approx(expected_exp, abs=2)

	def test_raises_before_init(self):
		with pytest.raises(RuntimeError, match="was not initialized"):
			AuthManager().create_access_token(sub="user-1")

	def test_is_initialized_decorator_raises_when_class_instance_is_none(self, keypair):
		# Отдельная ветка от _check_initialized: здесь проверяется именно
		# AuthManager._instance (уровень класса), а не состояние конкретного self.
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		AuthManager._instance = None  # имитируем "класс ещё не создавал синглтон"
		with pytest.raises(RuntimeError, match="was not initialized"):
			manager.create_access_token(sub="user-1")


class TestJWTValidatorCall:
	async def test_raises_runtime_error_when_manager_not_initialized(self):
		manager = AuthManager()
		validator = JWTValidator(
			manager=manager,
			token_extractor=TokenExtractor(source=TokenSource.HEADER),
			required_type=None,
		)

		with pytest.raises(RuntimeError):
			await validator(request=_make_request(), authorization=None)

	async def test_missing_token_raises_401(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		with pytest.raises(HTTPException) as exc:
			await manager.require_access_token(
				request=_make_request(), authorization=None
			)
		assert exc.value.status_code == 401
		assert "Token required" in exc.value.detail

	async def test_valid_token_returns_payload_and_sets_context(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)
		token = manager.create_access_token(sub="user-1")

		result = await manager.require_access_token(
			request=_make_request(), authorization=token
		)

		assert result["sub"] == "user-1"
		assert current_token.get() == result

	async def test_wrong_token_type_raises_401(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)
		token = manager.create_refresh_token(sub="user-1")

		with pytest.raises(HTTPException) as exc:
			await manager.require_access_token(
				request=_make_request(), authorization=token
			)
		assert exc.value.status_code == 401
		assert "Invalid token type" in exc.value.detail

	async def test_invalid_signature_without_jwks_returns_401_immediately(
		self, keypair
	):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		other_private, _ = generate_ec_keypair()
		forged = JWTHandler(public_key=public_pem, private_key=other_private).encode(
			"user-1", {}
		)

		with pytest.raises(HTTPException) as exc:
			await manager.require_access_token(
				request=_make_request(), authorization=forged
			)
		assert exc.value.status_code == 401
		assert "Invalid or expired token" in exc.value.detail

	async def test_invalid_signature_with_jwks_triggers_refresh_and_succeeds(
		self, keypair, monkeypatch
	):
		_, old_public = keypair
		new_private, new_public = generate_ec_keypair()

		manager = AuthManager()
		manager.jwt_handler = JWTHandler(
			public_key=old_public
		)  # стартуем со СТАРОГО публичного ключа
		manager.is_initialized = True
		manager._jwks_url = "https://example.com/jwks.json"
		manager._last_jwks_fetch = datetime.now(timezone.utc) - timedelta(
			minutes=10
		)  # вне cooldown

		async def fake_fetch(url, alg="ES256"):
			return new_public

		monkeypatch.setattr(manager_module, "fetch_public_key_pem", fake_fetch)

		# токен подписан НОВЫМ приватным ключом — старый публичный его не провалидирует,
		# только после автоматического рефреша на новый публичный ключ.
		token = JWTHandler(public_key=new_public, private_key=new_private).encode(
			"user-1", {}, token_type=TokenType.ACCESS
		)

		result = await manager.require_access_token(
			request=_make_request(), authorization=token
		)

		assert result["sub"] == "user-1"
		assert manager.jwt_handler.public_key == new_public

	async def test_invalid_signature_with_jwks_refresh_does_not_help(
		self, keypair, monkeypatch
	):
		_, old_public = keypair

		manager = AuthManager()
		manager.jwt_handler = JWTHandler(public_key=old_public)
		manager.is_initialized = True
		manager._jwks_url = "https://example.com/jwks.json"
		manager._last_jwks_fetch = datetime.now(timezone.utc) - timedelta(minutes=10)

		async def fake_fetch(url, alg="ES256"):
			return old_public  # рефреш "успешен", но ключ тот же — подпись всё равно не сойдётся

		monkeypatch.setattr(manager_module, "fetch_public_key_pem", fake_fetch)

		other_private, _ = generate_ec_keypair()
		forged = JWTHandler(public_key=old_public, private_key=other_private).encode(
			"user-1", {}
		)

		with pytest.raises(HTTPException) as exc:
			await manager.require_access_token(
				request=_make_request(), authorization=forged
			)
		assert exc.value.status_code == 401

	async def test_invalid_signature_refresh_returns_false_stays_401(self, keypair):
		# _try_refresh_jwks() возвращает False (в пределах cooldown) — отдельная
		# ветка от "рефреш прошёл, но ключ не помог".
		_, public_pem = keypair
		manager = AuthManager()
		manager.jwt_handler = JWTHandler(public_key=public_pem)
		manager.is_initialized = True
		manager._jwks_url = "https://example.com/jwks.json"
		manager._last_jwks_fetch = datetime.now(
			timezone.utc
		)  # внутри cooldown -> _try_refresh_jwks() сразу False

		other_private, _ = generate_ec_keypair()
		forged = JWTHandler(public_key=public_pem, private_key=other_private).encode(
			"user-1", {}
		)

		with pytest.raises(HTTPException) as exc:
			await manager.require_access_token(
				request=_make_request(), authorization=forged
			)
		assert exc.value.status_code == 401

	async def test_payload_loader_returning_none_raises_401(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(
			public_key=public_pem,
			private_key=private_pem,
			payload_loader=lambda p: None,
		)
		token = manager.create_access_token(sub="user-1")

		with pytest.raises(HTTPException) as exc:
			await manager.require_access_token(
				request=_make_request(), authorization=token
			)
		assert exc.value.status_code == 401
		assert "Could not load user" in exc.value.detail

	async def test_cookie_source_reads_from_cookies(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)
		token = manager.create_refresh_token(sub="user-1")

		result = await manager.require_refresh(
			request=_make_request(cookies={"refreshToken": token}), authorization=None
		)
		assert result["sub"] == "user-1"


class TestDecodeHelper:
	def test_valid_token(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)
		token = manager.create_access_token(sub="user-1")

		payload, sig_error = manager.require_access_token._decode(token)
		assert payload["sub"] == "user-1"
		assert sig_error is False

	def test_invalid_signature(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)

		other_private, _ = generate_ec_keypair()
		forged = JWTHandler(public_key=public_pem, private_key=other_private).encode(
			"user-1", {}
		)

		payload, sig_error = manager.require_access_token._decode(forged)
		assert payload is None
		assert sig_error is True

	def test_other_pyjwt_error_is_not_flagged_as_signature_error(self, keypair):
		private_pem, public_pem = keypair
		manager = AuthManager()
		manager.init_app(public_key=public_pem, private_key=private_pem)
		token = manager.create_access_token(
			sub="user-1", expires_delta=timedelta(seconds=-100)
		)

		payload, sig_error = manager.require_access_token._decode(token)
		assert payload is None
		assert sig_error is False
