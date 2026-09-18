import pytest
from fastapi import HTTPException

import bc_fastapi.common.security.permissions as permissions_module
from bc_fastapi.api.deps import (
	BcPermRem,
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
