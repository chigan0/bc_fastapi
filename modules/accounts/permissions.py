from bc_fastapi.common.security.registry import ModulePermissions, auto


class UserPerms(ModulePermissions, prefix="users"):
    VIEW = auto()
    VIEW_ALL = auto()
    CREATE = auto()
    UPDATE = auto()
    DELETE = auto()
    BLOCK = auto()
    VIEW_ROLES = auto()
    ASSIGN_ROLE = auto()
    REVOKE_ROLE = auto()
