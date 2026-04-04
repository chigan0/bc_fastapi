from bc_fastapi.common.security.registry import ModulePermissions, auto


class RolePerms(ModulePermissions, prefix="roles"):
    VIEW = auto()
    VIEW_ALL = auto()
    CREATE = auto()
    UPDATE = auto()
    DELETE = auto()


class PermissionPerms(ModulePermissions, prefix="permissions"):
    VIEW_ALL = auto()
