import bc_fastapi.common.security.permissions as permissions_module
from bc_fastapi.common.security.permissions import (
	permission_matches,
	granted_permissions,
	superuser_permissions,
)
from bc_fastapi.common.security.registry import PermDef


class FakeSettings:
	class permissions:
		wildcard_enabled = False


class TestPermissionMatches:
	def test_exact_match(self):
		assert permission_matches(
			"tenant:create", {"tenant:create"}, wildcard_enabled=False
		)

	def test_no_match_without_wildcard_disabled(self):
		assert not permission_matches(
			"tenant:create", {"tenant:*"}, wildcard_enabled=False
		)

	def test_wildcard_matches_when_enabled(self):
		assert permission_matches("tenant:create", {"tenant:*"}, wildcard_enabled=True)

	def test_wildcard_does_not_leak_across_prefixes(self):
		assert not permission_matches(
			"tenant:create", {"role:*"}, wildcard_enabled=True
		)

	def test_no_match_when_neither_exact_nor_wildcard(self):
		assert not permission_matches(
			"tenant:create", {"tenant:read"}, wildcard_enabled=True
		)

	def test_permdef_input_is_supported(self):
		# required часто приходит как PermDef (BcPermRem.permission), не голый str.
		perm = PermDef("tenant:create")
		assert permission_matches(perm, {"tenant:*"}, wildcard_enabled=True)


class TestGrantedPermissions:
	def test_reads_permissions_and_wildcard_flag(self, monkeypatch):
		FakeSettings.permissions.wildcard_enabled = True
		monkeypatch.setattr(permissions_module, "get_settings", lambda: FakeSettings())

		user_perms, wildcard_enabled = granted_permissions(
			{"permissions": ["tenant:*"]}
		)
		assert user_perms == {"tenant:*"}
		assert wildcard_enabled is True

	def test_missing_permissions_key_defaults_to_empty_set(self, monkeypatch):
		FakeSettings.permissions.wildcard_enabled = False
		monkeypatch.setattr(permissions_module, "get_settings", lambda: FakeSettings())

		user_perms, wildcard_enabled = granted_permissions({})
		assert user_perms == set()
		assert wildcard_enabled is False


class TestSuperuserPermissions:
	def test_wildcard_enabled_collapses_to_one_per_prefix(self, monkeypatch):
		FakeSettings.permissions.wildcard_enabled = True
		monkeypatch.setattr(permissions_module, "get_settings", lambda: FakeSettings())

		names = ["tenant:create", "tenant:delete", "users:view", "roles:create"]
		result = superuser_permissions(names)

		assert sorted(result) == ["roles:*", "tenant:*", "users:*"]

	def test_wildcard_disabled_returns_all_names_as_is(self, monkeypatch):
		FakeSettings.permissions.wildcard_enabled = False
		monkeypatch.setattr(permissions_module, "get_settings", lambda: FakeSettings())

		names = ["tenant:create", "tenant:delete", "users:view"]
		result = superuser_permissions(names)

		assert result == names

	def test_accepts_any_iterable_not_just_list(self, monkeypatch):
		FakeSettings.permissions.wildcard_enabled = True
		monkeypatch.setattr(permissions_module, "get_settings", lambda: FakeSettings())

		result = superuser_permissions(n for n in ["tenant:create", "tenant:delete"])
		assert result == ["tenant:*"]

	def test_empty_input_returns_empty_list(self, monkeypatch):
		FakeSettings.permissions.wildcard_enabled = True
		monkeypatch.setattr(permissions_module, "get_settings", lambda: FakeSettings())

		assert superuser_permissions([]) == []
