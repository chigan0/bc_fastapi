_DEFAULT_GROUP = "__default__"


class PermissionRegistry:
    """Глобальный реестр всех permissions из всех модулей."""
    _permissions: dict[str, set[str]] = {}

    @classmethod
    def get_all(cls) -> list[str]:
        result: set[str] = set()
        for perms in cls._permissions.values():
            result |= perms
        return list(result)

    @classmethod
    def get_group(cls, group: str) -> list[str]:
        return list(cls._permissions.get(group, set()))

    @classmethod
    def register(cls, permission: str, group: str = _DEFAULT_GROUP) -> None:
        cls._permissions.setdefault(group, set()).add(permission)


class _Auto:
    """Marker for auto-gen permission name."""
    __slots__ = ()


def auto() -> str:
    """Marker: the values will be '{prefix}:{attr.lower()}'."""
    return _Auto()  # type: ignore[return-value]


class ModulePermissions:
    """Базовый класс для объявления permissions в модулях.

    Пример::

        class TicketPerms(ModulePermissions, prefix="tickets", group="tickets"):
            CREATE = auto()      # -> "tickets:create"
            READ = auto()        # -> "tickets:read"
            SPECIAL = "custom"   # -> "custom"

        PermissionRegistry.get_group("tickets")  # ["tickets:create", "tickets:read", "custom"]
        PermissionRegistry.get_all()             # все права всех групп
    """

    def __init_subclass__(cls, prefix: str = "", group: str = _DEFAULT_GROUP, **kwargs):
        super().__init_subclass__(**kwargs)

        for key, value in list(cls.__dict__.items()):
            if key.startswith("_"):
                continue

            if isinstance(value, _Auto):
                if not prefix:
                    raise ValueError(
                        f"{cls.__name__}: auto() requires 'prefix' — "
                        f"use class {cls.__name__}(ModulePermissions, prefix=\"...\")"
                    )
                value = f"{prefix}:{key.lower()}"
                setattr(cls, key, value)

            if isinstance(value, str):
                PermissionRegistry.register(value, group=group)
