import pytest

from bc_fastapi.common.security.registry import (
	PermDef,
	PermissionRegistry,
	ModulePermissions,
	auto,
)

# reset_permission_registry (autouse) — в tests/common/security/conftest.py


class TestPermDef:
	def test_str_returns_code(self):
		assert str(PermDef("tenant:create")) == "tenant:create"

	def test_repr(self):
		assert repr(PermDef("tenant:create")) == "PermDef('tenant:create')"

	def test_equal_to_matching_permdef(self):
		assert PermDef("tenant:create") == PermDef("tenant:create")

	def test_not_equal_to_different_permdef(self):
		assert PermDef("tenant:create") != PermDef("tenant:delete")

	def test_equal_to_matching_str(self):
		assert PermDef("tenant:create") == "tenant:create"
		assert "tenant:create" == PermDef("tenant:create")

	def test_not_equal_to_other_type(self):
		assert (PermDef("tenant:create") == 123) is False

	def test_hash_matches_code_hash(self):
		assert hash(PermDef("tenant:create")) == hash("tenant:create")

	def test_works_as_set_member_against_strings(self):
		# На этом держится permission_matches/RequirePermission: PermDef
		# должен находиться по membership в set[str].
		granted = {"tenant:create", "tenant:read"}
		assert PermDef("tenant:create") in granted

	def test_label_and_plural_stored(self):
		perm = PermDef("tenant:create", label="Создать", plural="Создания")
		assert perm.label == "Создать"
		assert perm.plural == "Создания"


class TestPermissionRegistry:
	def test_register_and_get(self):
		perm = PermDef("test:x")
		PermissionRegistry.register(perm)
		assert PermissionRegistry.get("test:x") is perm

	def test_get_unknown_returns_none(self):
		assert PermissionRegistry.get("does:not-exist") is None

	def test_get_group(self):
		perm = PermDef("test:y")
		PermissionRegistry.register(perm, group="my_group")
		assert perm in PermissionRegistry.get_group("my_group")

	def test_get_group_unknown_returns_empty(self):
		assert PermissionRegistry.get_group("no_such_group") == []

	def test_get_all_includes_registered(self):
		perm = PermDef("test:z")
		PermissionRegistry.register(perm, group="g1")
		assert perm in PermissionRegistry.get_all()

	def test_get_all_excludes_group(self):
		perm = PermDef("test:excluded")
		PermissionRegistry.register(perm, group="to_exclude")
		assert perm not in PermissionRegistry.get_all(exclude_groups=["to_exclude"])
		assert perm in PermissionRegistry.get_all()


class TestModulePermissionsAuto:
	def test_auto_generates_prefixed_code(self):
		class _Perms(ModulePermissions, prefix="widgets", group="__registry_test__"):
			CREATE = auto()

		assert _Perms.CREATE == "widgets:create"
		assert isinstance(_Perms.CREATE, PermDef)

	def test_auto_registers_in_registry(self):
		class _Perms(ModulePermissions, prefix="widgets", group="__registry_test__"):
			CREATE = auto()

		assert PermissionRegistry.get("widgets:create") == _Perms.CREATE
		assert _Perms.CREATE in PermissionRegistry.get_group("__registry_test__")

	def test_auto_without_prefix_raises(self):
		with pytest.raises(ValueError):

			class _Perms(ModulePermissions):
				CREATE = auto()

	def test_auto_carries_label_and_plural(self):
		class _Perms(ModulePermissions, prefix="widgets", group="__registry_test__"):
			CREATE = auto(label="Создать", plural="Создания")

		assert _Perms.CREATE.label == "Создать"
		assert _Perms.CREATE.plural == "Создания"

	def test_plain_string_attribute_becomes_permdef(self):
		class _Perms(ModulePermissions, prefix="widgets", group="__registry_test__"):
			SPECIAL = "custom:code"

		assert isinstance(_Perms.SPECIAL, PermDef)
		assert _Perms.SPECIAL == "custom:code"
		assert PermissionRegistry.get("custom:code") == _Perms.SPECIAL

	def test_multiple_plain_string_attributes_all_register(self):
		# С одним атрибутом в классе цикл for в __init_subclass__ никогда не
		# "продолжает" на следующую итерацию после str-ветки — нужно минимум два.
		class _Perms(ModulePermissions, prefix="widgets", group="__registry_test__"):
			FIRST = "first:code"
			SECOND = "second:code"

		assert PermissionRegistry.get("first:code") == _Perms.FIRST
		assert PermissionRegistry.get("second:code") == _Perms.SECOND

	def test_existing_permdef_attribute_is_registered_as_is(self):
		existing = PermDef("already:defined")

		class _Perms(ModulePermissions, prefix="widgets", group="__registry_test__"):
			EXISTING = existing

		assert _Perms.EXISTING is existing
		assert PermissionRegistry.get("already:defined") is existing

	def test_unmatched_value_type_is_silently_ignored(self):
		# Значение, не подходящее ни под _Auto, ни под PermDef, ни под str —
		# просто пропускается циклом, без ошибки и без регистрации.
		class _Perms(ModulePermissions, prefix="widgets", group="__registry_test__"):
			IGNORED = 42
			CREATE = auto()

		assert _Perms.IGNORED == 42
		assert PermissionRegistry.get("widgets:create") == _Perms.CREATE

	def test_private_attributes_are_ignored(self):
		class _Perms(ModulePermissions, prefix="widgets", group="__registry_test__"):
			_internal = "should_not_register"
			CREATE = auto()

		assert PermissionRegistry.get("should_not_register") is None
