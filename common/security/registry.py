_DEFAULT_GROUP = "__default__"


class PermDef:
	"""Permission definition — не str, но сравнивается со строками."""

	__slots__ = ("code", "label", "plural")

	def __init__(self, code: str, label: str | None = None, plural: str | None = None):
		self.code   = code
		self.label  = label
		self.plural = plural

	def __str__(self) -> str:
		return self.code

	def __repr__(self) -> str:
		return f"PermDef({self.code!r})"

	def __eq__(self, other: object) -> bool:
		if isinstance(other, PermDef):
			return self.code == other.code
		if isinstance(other, str):
			return self.code == other
		return NotImplemented

	def __hash__(self) -> int:
		return hash(self.code)


class PermissionRegistry:
	"""Глобальный реестр всех permissions из всех модулей."""
	_permissions: dict[str, set[PermDef]] = {}
	_index: dict[str, PermDef] = {}

	@classmethod
	def get_all(cls, exclude_groups: list[str] | None = None) -> list[PermDef]:
		if not exclude_groups:
			return list(cls._index.values())
		excluded = {p for g in exclude_groups for p in cls._permissions.get(g, set())}
		return [p for p in cls._index.values() if p not in excluded]

	@classmethod
	def get_group(cls, group: str) -> list[PermDef]:
		return list(cls._permissions.get(group, set()))

	@classmethod
	def get(cls, permission: str) -> "PermDef | None":
		return cls._index.get(permission)

	@classmethod
	def register(cls, permission: PermDef, group: str = _DEFAULT_GROUP) -> None:
		cls._permissions.setdefault(group, set()).add(permission)
		cls._index[permission.code] = permission


class _Auto:
	"""Marker for auto-gen permission name."""
	__slots__ = ("label", "plural")

	def __init__(self, label: str | None = None, plural: str | None = None):
		self.label  = label
		self.plural = plural


def auto(label: str | None = None, plural: str | None = None) -> PermDef:
	"""Marker: resolved to PermDef('{prefix}:{attr.lower()}') with optional metadata."""
	return _Auto(label=label, plural=plural)  # type: ignore[return-value]


class ModulePermissions:
	"""Базовый класс для объявления permissions в модулях.

	Пример::

		class TicketPerms(ModulePermissions, prefix="tickets", group="tickets"):
			CREATE = auto()      # -> PermDef(code="tickets:create")
			READ = auto()        # -> PermDef(code="tickets:read")
			SPECIAL = "custom"   # -> PermDef(code="custom")

		PermissionRegistry.get_group("tickets")  # [PermDef(...), ...]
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
				value = PermDef(f"{prefix}:{key.lower()}", label=value.label, plural=value.plural)
				setattr(cls, key, value)
				PermissionRegistry.register(value, group=group)

			elif isinstance(value, PermDef):
				PermissionRegistry.register(value, group=group)

			elif isinstance(value, str):
				perm = PermDef(value)
				setattr(cls, key, perm)
				PermissionRegistry.register(perm, group=group)
