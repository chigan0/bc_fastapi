import inspect
from uuid import uuid4

import httpx
import pytest
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

import bc_fastapi.common.security.permissions as permissions_module
from bc_fastapi.api.deps import (
	BcPermRem,
	ClaimScope,
	RequirePermission,
	RequireAnyPermission,
	RequireExactOnePermission,
	EnrichPermission,
)
from bc_fastapi.common.security.registry import ModulePermissions, auto


class _TestPerms(ModulePermissions, prefix="tenant", group="__deps_test__"):
	CREATE = auto()


class _OtherPerms(ModulePermissions, prefix="role", group="__deps_test__"):
	CREATE = auto()


class FakeSettings:
	class permissions:
		wildcard_enabled = False


@pytest.fixture
def set_wildcard(monkeypatch):
	"""Подменяет settings.permissions.wildcard_enabled, читаемый внутри granted_permissions()."""

	def _set(enabled: bool):
		FakeSettings.permissions.wildcard_enabled = enabled
		monkeypatch.setattr(permissions_module, "get_settings", lambda: FakeSettings())

	return _set


class TestBcPermRem:
	def test_keeps_permdef_as_is(self):
		# permission часто приходит как PermDef (TenantPerms.CREATE) — PermDef теперь
		# сама по себе str, оборачивать/приводить не нужно.
		ref = BcPermRem(_TestPerms.CREATE)
		assert ref.permission == "tenant:create"
		assert isinstance(ref.permission, str)

	def test_str_dunder_returns_plain_string(self):
		ref = BcPermRem(_TestPerms.CREATE)
		assert str(ref) == "tenant:create"


class TestRequirePermission:
	async def test_exact_match_passes(self, set_wildcard):
		set_wildcard(False)
		check = RequirePermission(_TestPerms.CREATE)
		result = await check(
			token_payload={"sub": "u1", "permissions": ["tenant:create"]}
		)
		assert result["permissions"] == ["tenant:create"]

	async def test_missing_permission_denied(self, set_wildcard):
		set_wildcard(False)
		check = RequirePermission(_TestPerms.CREATE)
		with pytest.raises(HTTPException) as exc:
			await check(token_payload={"sub": "u1", "permissions": []})
		assert exc.value.status_code == 403

	async def test_wildcard_grants_when_enabled(self, set_wildcard):
		set_wildcard(True)
		check = RequirePermission(_TestPerms.CREATE)
		result = await check(token_payload={"sub": "u1", "permissions": ["tenant:*"]})
		assert result["permissions"] == ["tenant:*"]

	async def test_wildcard_denied_when_disabled(self, set_wildcard):
		set_wildcard(False)
		check = RequirePermission(_TestPerms.CREATE)
		with pytest.raises(HTTPException) as exc:
			await check(token_payload={"sub": "u1", "permissions": ["tenant:*"]})
		assert exc.value.status_code == 403

	async def test_unrelated_wildcard_does_not_grant(self, set_wildcard):
		set_wildcard(True)
		check = RequirePermission(_TestPerms.CREATE)
		with pytest.raises(HTTPException):
			await check(token_payload={"sub": "u1", "permissions": ["role:*"]})


class TestClaimScopeResolveAttacks:
	def test_truthy_non_bool_is_superuser_does_not_bypass(self):
		# Только настоящий True — строка "true" в токене суперюзером не делает.
		for fake in ("true", 1, "1", ["x"]):
			with pytest.raises(HTTPException) as exc:
				ClaimScope("tenant_uuid").resolve({"is_superuser": fake})
			assert exc.value.status_code == 403, fake

	def test_missing_claim_is_403(self):
		with pytest.raises(HTTPException) as exc:
			ClaimScope("tenant_uuid").resolve({"sub": "u1"})
		assert exc.value.status_code == 403

	def test_null_claim_is_403(self):
		with pytest.raises(HTTPException) as exc:
			ClaimScope("tenant_uuid").resolve({"tenant_uuid": None})
		assert exc.value.status_code == 403

	def test_foreign_value_is_404(self):
		scope = ClaimScope("tenant_uuid", match=lambda: None)
		with pytest.raises(HTTPException) as exc:
			scope.resolve({"tenant_uuid": "A"}, matched={"B"})
		assert exc.value.status_code == 404

	def test_match_none_is_404(self):
		scope = ClaimScope("tenant_uuid", match=lambda: None)
		with pytest.raises(HTTPException) as exc:
			scope.resolve({"tenant_uuid": "A"}, matched=None)
		assert exc.value.status_code == 404

	def test_empty_collection_is_404(self):
		scope = ClaimScope("tenant_uuid", match=lambda: None)
		for empty in (set(), [], ()):
			with pytest.raises(HTTPException):
				scope.resolve({"tenant_uuid": "A"}, matched=empty)

	def test_substring_is_not_membership(self):
		# Строка — это ОДНО значение, а не коллекция символов: "A" не должен
		# "входить" в "ABC", как было бы при `value in matched`.
		scope = ClaimScope("tenant_uuid", match=lambda: None)
		with pytest.raises(HTTPException):
			scope.resolve({"tenant_uuid": "A"}, matched="ABC")

	def test_unresolved_match_fails_closed(self):
		# match задан, но значение не передали (вызов мимо DI) — нельзя молча
		# пропустить без проверки.
		scope = ClaimScope("tenant_uuid", match=lambda: None)
		with pytest.raises(RuntimeError):
			scope.resolve({"tenant_uuid": "A"})

	def test_custom_not_found_status(self):
		scope = ClaimScope("tenant_uuid", match=lambda: None, not_found_status=403)
		with pytest.raises(HTTPException) as exc:
			scope.resolve({"tenant_uuid": "A"}, matched=["B"])
		assert exc.value.status_code == 403
		# 403 с detail "Not found" вводил бы в заблуждение.
		assert exc.value.detail == "Access denied"

	def test_default_404_says_not_found(self):
		scope = ClaimScope("tenant_uuid", match=lambda: None)
		with pytest.raises(HTTPException) as exc:
			scope.resolve({"tenant_uuid": "A"}, matched=["B"])
		assert exc.value.detail == "Not found"


class TestClaimScopeResolveHappy:
	def test_superuser_is_unscoped(self):
		assert ClaimScope("tenant_uuid").resolve({"is_superuser": True}) is None

	def test_superuser_needs_no_claim_and_skips_match(self):
		scope = ClaimScope("tenant_uuid", match=lambda: None)
		assert scope.resolve({"is_superuser": True}, matched=None) is None

	def test_non_superuser_gets_claim_value(self):
		assert ClaimScope("tenant_uuid").resolve({"tenant_uuid": "A"}) == "A"

	def test_uuid_and_str_compare_equal(self):
		value = uuid4()
		scope = ClaimScope("tenant_uuid", match=lambda: None)
		assert scope.resolve({"tenant_uuid": str(value)}, matched={value}) == str(value)
		assert scope.resolve({"tenant_uuid": value}, matched=str(value)) == str(value)


class TestRequirePermissionSignature:
	def test_without_scope_signature_is_unchanged(self):
		params = inspect.signature(RequirePermission(_TestPerms.CREATE)).parameters
		assert list(params) == ["token_payload"]

	def test_scope_without_match_adds_nothing(self):
		check = RequirePermission(_TestPerms.CREATE, scope=ClaimScope("tenant_uuid"))
		assert list(inspect.signature(check).parameters) == ["token_payload"]

	def test_scope_with_match_adds_dependency(self):
		check = RequirePermission(
			_TestPerms.CREATE, scope=ClaimScope("tenant_uuid", match=lambda: None)
		)
		assert list(inspect.signature(check).parameters) == ["token_payload", "scope_match"]


# ── ClaimScope через настоящий DI FastAPI ─────────────────────────────

_ITEMS: dict[str, set[str]] = {
	"item-a": {"A"},
	"item-b": {"B"},
	"item-ab": {"A", "B"},
}


def _get_items() -> dict[str, set[str]]:
	"""Под-зависимость match — проверяет, что у match работает свой DI."""
	return _ITEMS


def _item_tenants(item_id: str, items: dict = Depends(_get_items)) -> set[str] | None:
	return items.get(item_id)


class _LinkBody(BaseModel):
	tenant_uuid: str
	note: str


def _body_tenant(data: _LinkBody) -> str:
	return data.tenant_uuid


def _build_app() -> tuple[FastAPI, list[RequirePermission]]:
	app = FastAPI()

	list_check = RequirePermission(_TestPerms.CREATE, scope=ClaimScope("tenant_uuid"))
	item_check = RequirePermission(
		_TestPerms.CREATE, scope=ClaimScope("tenant_uuid", match=_item_tenants)
	)
	link_check = RequirePermission(
		_TestPerms.CREATE, scope=ClaimScope("tenant_uuid", match=_body_tenant)
	)

	@app.get("/items/")
	async def list_items(token=Depends(list_check)):
		return {"scope": token["scope"]}

	@app.get("/items/{item_id}")
	async def get_item(item_id: str, token=Depends(item_check)):
		return {"item": item_id, "scope": token["scope"]}

	@app.post("/link/")
	async def link(data: _LinkBody, token=Depends(link_check)):
		# Тело прочитано и ручкой, и match — оба видят одни и те же данные.
		return {"note": data.note, "scope": token["scope"]}

	return app, [list_check, item_check, link_check]


def _token_dependency(check: RequirePermission):
	"""Ровно та зависимость токена, которую check отдаёт FastAPI в сигнатуре —
	auth_manager.require_access_token создаёт новый валидатор на каждое
	обращение, так что по нему самому override не найти."""
	return inspect.signature(check).parameters["token_payload"].default.dependency


@pytest.fixture
def http(set_wildcard):
	set_wildcard(False)
	app, checks = _build_app()
	state = {"token": {}}
	for check in checks:
		app.dependency_overrides[_token_dependency(check)] = lambda: state["token"]

	async def _request(method: str, path: str, token: dict, **kwargs):
		state["token"] = token
		async with httpx.AsyncClient(
			transport=httpx.ASGITransport(app=app), base_url="http://test"
		) as client:
			return await client.request(method, path, **kwargs)

	return _request


_PERMS = {"permissions": ["tenant:create"]}


class TestRequirePermissionScopeHttpAttacks:
	async def test_foreign_resource_is_404(self, http):
		r = await http("GET", "/items/item-b", {**_PERMS, "tenant_uuid": "A"})
		assert r.status_code == 404

	async def test_unknown_resource_is_404_same_as_foreign(self, http):
		r = await http("GET", "/items/nope", {**_PERMS, "tenant_uuid": "A"})
		assert r.status_code == 404

	async def test_permission_without_claim_is_403(self, http):
		r = await http("GET", "/items/item-a", {**_PERMS})
		assert r.status_code == 403

	async def test_permission_without_claim_on_list_is_403(self, http):
		# Не суперюзер и без claim — не должен получить scope=None ("всё").
		r = await http("GET", "/items/", {**_PERMS})
		assert r.status_code == 403

	async def test_fake_superuser_flag_does_not_bypass(self, http):
		r = await http(
			"GET", "/items/item-b", {**_PERMS, "tenant_uuid": "A", "is_superuser": "true"}
		)
		assert r.status_code == 404

	async def test_missing_permission_is_403_even_for_own_resource(self, http):
		r = await http("GET", "/items/item-a", {"permissions": [], "tenant_uuid": "A"})
		assert r.status_code == 403

	async def test_missing_permission_hides_existence(self, http):
		# Без права — 403 и для чужого, и для несуществующего ресурса: по коду
		# ответа нельзя понять, существует ли он.
		token = {"permissions": [], "tenant_uuid": "A"}
		assert (await http("GET", "/items/item-b", token)).status_code == 403
		assert (await http("GET", "/items/nope", token)).status_code == 403

	async def test_body_match_foreign_tenant_is_404(self, http):
		r = await http(
			"POST", "/link/", {**_PERMS, "tenant_uuid": "A"},
			json={"tenant_uuid": "B", "note": "hi"},
		)
		assert r.status_code == 404

	async def test_claim_in_query_or_header_is_ignored(self, http):
		# Ограничение берётся ТОЛЬКО из токена — подсунуть tenant_uuid через
		# query или заголовок нельзя.
		r = await http(
			"GET", "/items/item-b", {**_PERMS, "tenant_uuid": "A"},
			params={"tenant_uuid": "B"}, headers={"tenant_uuid": "B"},
		)
		assert r.status_code == 404


class TestRequirePermissionScopeHttpHappy:
	async def test_list_gets_claim_as_scope(self, http):
		r = await http("GET", "/items/", {**_PERMS, "tenant_uuid": "A"})
		assert r.status_code == 200
		assert r.json() == {"scope": "A"}

	async def test_list_superuser_is_unscoped(self, http):
		# Суперюзер получает все права в токене при выдаче (superuser_permissions).
		r = await http("GET", "/items/", {**_PERMS, "is_superuser": True})
		assert r.status_code == 200
		assert r.json() == {"scope": None}

	async def test_own_resource_passes(self, http):
		r = await http("GET", "/items/item-a", {**_PERMS, "tenant_uuid": "A"})
		assert r.status_code == 200
		assert r.json() == {"item": "item-a", "scope": "A"}

	async def test_resource_shared_between_tenants_passes(self, http):
		r = await http("GET", "/items/item-ab", {**_PERMS, "tenant_uuid": "B"})
		assert r.status_code == 200

	async def test_superuser_reaches_any_resource(self, http):
		r = await http("GET", "/items/item-b", {**_PERMS, "is_superuser": True})
		assert r.status_code == 200
		assert r.json()["scope"] is None

	async def test_body_match_own_tenant_passes(self, http):
		r = await http(
			"POST", "/link/", {**_PERMS, "tenant_uuid": "A"},
			json={"tenant_uuid": "A", "note": "hi"},
		)
		assert r.status_code == 200
		assert r.json() == {"note": "hi", "scope": "A"}


class TestRequireAnyPermission:
	async def test_passes_on_match(self, set_wildcard):
		set_wildcard(False)
		check = RequireAnyPermission(
			BcPermRem(_TestPerms.CREATE, role="tenant_admin"),
			BcPermRem(_OtherPerms.CREATE, role="role_admin"),
		)
		result = await check(
			token_payload={"sub": "u1", "permissions": ["role:create"]}
		)
		assert result["meta"] == {"role": "role_admin"}

	async def test_wildcard_matches_any(self, set_wildcard):
		set_wildcard(True)
		check = RequireAnyPermission(
			BcPermRem(_TestPerms.CREATE, role="tenant_admin"),
			BcPermRem(_OtherPerms.CREATE, role="role_admin"),
		)
		result = await check(token_payload={"sub": "u1", "permissions": ["role:*"]})
		assert result["meta"] == {"role": "role_admin"}

	async def test_none_match_denied(self, set_wildcard):
		set_wildcard(True)
		check = RequireAnyPermission(BcPermRem(_TestPerms.CREATE))
		with pytest.raises(HTTPException):
			await check(token_payload={"sub": "u1", "permissions": []})


class TestRequireExactOnePermission:
	async def test_single_match_passes(self, set_wildcard):
		set_wildcard(True)
		check = RequireExactOnePermission(
			BcPermRem(_TestPerms.CREATE, role="tenant_admin"),
			BcPermRem(_OtherPerms.CREATE, role="role_admin"),
		)
		result = await check(token_payload={"sub": "u1", "permissions": ["tenant:*"]})
		assert result["meta"] == {"role": "tenant_admin"}

	async def test_no_match_denied(self, set_wildcard):
		set_wildcard(True)
		check = RequireExactOnePermission(BcPermRem(_TestPerms.CREATE))
		with pytest.raises(HTTPException) as exc:
			await check(token_payload={"sub": "u1", "permissions": []})
		assert exc.value.status_code == 403

	async def test_multiple_matches_conflict(self, set_wildcard):
		set_wildcard(False)
		check = RequireExactOnePermission(
			BcPermRem(_TestPerms.CREATE),
			BcPermRem(_OtherPerms.CREATE),
		)
		with pytest.raises(HTTPException) as exc:
			await check(
				token_payload={
					"sub": "u1",
					"permissions": ["tenant:create", "role:create"],
				}
			)
		assert exc.value.status_code == 400


class TestEnrichPermission:
	async def test_always_passes_with_meta_when_matched(self, set_wildcard):
		set_wildcard(True)
		check = EnrichPermission(BcPermRem(_TestPerms.CREATE, role="tenant_admin"))
		result = await check(token_payload={"sub": "u1", "permissions": ["tenant:*"]})
		assert result["meta"] == {"role": "tenant_admin"}

	async def test_always_passes_without_meta_when_not_matched(self, set_wildcard):
		set_wildcard(True)
		check = EnrichPermission(BcPermRem(_TestPerms.CREATE, role="tenant_admin"))
		token = {"sub": "u1", "permissions": []}
		result = await check(token_payload=token)
		assert result == token
