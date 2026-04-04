from bc_fastapi.common.security.registry import ModulePermissions, auto


class {{MODULE_NAME.capitalize}}Perms(ModulePermissions, prefix="{{MODULE_NAME}}"):
    CREATE = auto()
    READ = auto()
    UPDATE = auto()
    DELETE = auto()
