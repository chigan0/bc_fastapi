from typing import Set

class PermissionRegistry:
    """Глобальный реестр всех permissions из всех модулей."""
    _permissions: Set[str] = set()

    @classmethod
    def get_all(cls) -> list[str]:
        return list(cls._permissions)

    @classmethod
    def register(cls, permission: str) -> None:
        cls._permissions.add(permission)


class _Auto:
    """Marker for auro-gen permission name."""
    __slots__ = ()


def auto() -> str:
    """Marker: the values will be '{prefix}:{attr.lower()}'."""
    return _Auto()


class ModulePermissions:
    """Базовый класс для объявления permissions в модулях.

    Пример::

        class TicketPerms(ModulePermissions, prefix="tickets"):
            CREATE = auto()        # -> "tickets:create"
            READ = auto()          # -> "tickets:read"
            EXPORT_PDF = auto()    # -> "tickets:export_pdf"
            SPECIAL = "custom:name"  # -> "custom:name"
    """
    def __init_subclass__(cls, prefix: str = "", **kwargs):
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
                PermissionRegistry.register(value)
