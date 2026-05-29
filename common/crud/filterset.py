from __future__ import annotations
import inspect
from enum import Enum

from fastapi import Depends
from pydantic.alias_generators import to_camel

from bc_fastapi.common.base_dto import BaseDtoApi
from bc_fastapi.common.crud.enums import Lookup
from bc_fastapi.common.crud.filters import build_filter_dependency, build_or_group_dependency
from bc_fastapi.common.enums import LabeledEnum
from bc_fastapi.core.debug import debug_print

_RANGE_LOOKUPS = {Lookup.gt, Lookup.gte, Lookup.lt, Lookup.lte}


class FilterFieldSchema(BaseDtoApi):
	lookups: list[str]
	choices: list[dict] | None = None
	value_key: str | None = None   # → valueKey
	label_key: str | None = None   # → labelKey
	source: str | None = None
	widget: str
	priority: str
	label: str | None = None


class FilterPriority(str, Enum):
	high = "high"
	low  = "low"


class BcOrGroup:
	"""
	Combine multiple fields into a single query param with OR logic.

	Each item in fields is either:
	  - a str               → field name, lookup taken from FilterField.lookups[0]
	  - a bare FilterField  → lookup taken from field.lookups[0]
	  - a tuple (FilterField | str, Lookup) → explicit lookup

	Example:
		class MyFilterSet(FilterSet):
			name_ru = FilterField([Lookup.icontains])
			name_kz = FilterField([Lookup.icontains])

			class Config:
				or_groups = [
					BcOrGroup("search", fields=["name_ru", "name_kz"]),
				]

		?search=ТОО → WHERE (name_ru ILIKE '%ТОО%' OR name_kz ILIKE '%ТОО%')
	"""
	def __init__(self, param: str, fields: list, priority: FilterPriority = FilterPriority.low, label: str | None = None):
		self.param = param
		self.fields = fields
		self.priority = priority
		self.label = label


def _detect_widget(field: FilterField) -> str:
	if field.choices is not None:
		return "select"

	if field.source is not None:
		return "async-select"

	if _RANGE_LOOKUPS & set(field.lookups):
		return "range"
	return "input"


def _normalize_or_item(item, fields_map: dict[str, FilterField]) -> tuple[str, Lookup]:
	if isinstance(item, str):
		f = fields_map.get(item)
		if f is None:
			raise ValueError(f"BcOrGroup: поле '{item}' не найдено в FilterSet")
		if len(f.lookups) > 1:
			debug_print(f"BcOrGroup: '{item}' has multiple lookups {f.lookups}, using first: {f.lookups[0]}")
		return (item, f.lookups[0])
	if isinstance(item, tuple):
		f, lookup = item
		return (f if isinstance(f, str) else f._attr_name, lookup)
	if len(item.lookups) > 1:
		debug_print(f"BcOrGroup: '{item._attr_name}' has multiple lookups, using first: {item.lookups[0]}")
	return (item._attr_name, item.lookups[0])


class FilterField:
	"""
	Declare a filterable field on a FilterSet.

	Example:
		class TicketFilter(FilterSet):
			status         = FilterField([Lookup.exact], choices=TicketStatus)
			priority       = FilterField([Lookup.exact], choices=TicketPriority)
			facility__uuid = FilterField([Lookup.exact], source="/api/v1/facilities/")
			title          = FilterField([Lookup.icontains])
			created_at     = FilterField([Lookup.gte, Lookup.lte], widget="datepicker")
	"""
	def __set_name__(self, _, name):
		self._attr_name = name

	def __init__(
		self,
		lookups: list[Lookup],
		field: str | None = None,
		label: str | None = None,
		priority: FilterPriority = FilterPriority.low,
		choices=None,
		source: str | None = None,
		value_key: str = "uuid",
		label_key: str = "name",
		widget: str | None = None,
	):
		if choices is not None:
			if isinstance(choices, type) and issubclass(choices, Enum):
				if not issubclass(choices, LabeledEnum):
					raise TypeError(
						f"choices={choices.__name__} must inherit from LabeledEnum, not plain Enum. "
						f"Use LabeledEnum to declare value+label pairs."
					)
			else:
				for item in choices:
					if not isinstance(item, dict) or "value" not in item or "label" not in item:
						raise TypeError(
							f"choices list items must be dicts with 'value' and 'label' keys, got: {item!r}"
						)

		self._attr_name = None
		self.lookups = lookups
		self.field = field
		self.label = label
		self.priority = priority
		self.choices = choices
		self.source = source
		self.value_key = value_key
		self.label_key = label_key
		self.widget = widget


class FilterSet:
	"""
	Declarative filter class. Inherit and declare FilterField class-vars.

	In CrudRouter:
		list_config = RouteConfig(filter_class=TicketFilter)

	In regular @router route:
		@router.get("/", filter_class=TicketFilter, response_model=...)
		async def list_items(filters=Depends(TicketFilter.as_dependency(Ticket))):
			clauses = filters  # list of SQLAlchemy WHERE clauses
	"""

	_normalized_or_groups: list[tuple[str, list[tuple[str, Lookup]]]] = []
	_or_group_fields: set[str] = set()

	def __init_subclass__(cls, **kwargs):
		super().__init_subclass__(**kwargs)

		fields_map = {k: v for k, v in vars(cls).items() if isinstance(v, FilterField)}
		raw_or_groups = getattr(getattr(cls, "Config", None), "or_groups", [])

		cls._normalized_or_groups = [
			(g.param, [_normalize_or_item(i, fields_map) for i in g.fields], g.priority, g.label)
			for g in raw_or_groups
		]
		cls._or_group_fields = {
			name for _, fields, *_ in cls._normalized_or_groups for name, _ in fields
		}

	@classmethod
	def fields(cls) -> dict[str, FilterField]:
		return {k: v for k, v in vars(cls).items() if isinstance(v, FilterField)}

	@classmethod
	def _param_name(cls, field_name: str) -> str:
		return to_camel(field_name.replace("__", "_"))

	@classmethod
	def as_dependency(cls, model):
		"""Returns a FastAPI dependency bound to the given SQLAlchemy model."""

		filters_dict = {
			(v.field or k): v.lookups
			for k, v in cls.fields().items()
			if k not in cls._or_group_fields
		}
		param_overrides = {
			(v.field or k): cls._param_name(v.field or k)
			for k, v in cls.fields().items()
		}
		base_dep = build_filter_dependency(model, filters_dict, param_overrides)

		if not cls._normalized_or_groups:
			return base_dep

		or_deps = [build_or_group_dependency(model, param, fields) for param, fields, *_ in cls._normalized_or_groups]

		def _combined(
			base: list = Depends(base_dep),
			**kwargs,
		):
			clauses = list(base)
			for dep_result in kwargs.values():
				if dep_result is not None:
					clauses.append(dep_result)
			return clauses

		params = [
			inspect.Parameter(
				f"_or_{i}",
				inspect.Parameter.KEYWORD_ONLY,
				default=Depends(dep),
			)
			for i, dep in enumerate(or_deps)
		]
		params.insert(0, inspect.Parameter("base", inspect.Parameter.POSITIONAL_OR_KEYWORD, default=Depends(base_dep)))
		_combined.__signature__ = inspect.Signature(params)

		return _combined

	@classmethod
	def options_schema(cls) -> dict[str, dict]:
		result = {}
		fields_map = cls.fields()

		for k, v in fields_map.items():
			if k in cls._or_group_fields:
				continue

			choices = None
			value_key = None
			label_key = None

			if v.choices is not None:
				if isinstance(v.choices, type) and issubclass(v.choices, LabeledEnum):
					choices = [{"value": c.value, "label": c.label} for c in v.choices]
				elif isinstance(v.choices, type) and issubclass(v.choices, Enum):
					choices = [{"value": c.value} for c in v.choices]
				else:
					choices = [c if isinstance(c, dict) else {"value": c} for c in v.choices]
				value_key = "value"
				label_key = "label"

			if v.source is not None:
				value_key = v.value_key
				label_key = v.label_key

			schema = FilterFieldSchema(
				lookups=[l.value for l in v.lookups],
				choices=choices,
				value_key=value_key,
				label_key=label_key,
				source=v.source,
				widget=v.widget or _detect_widget(v),
				priority=v.priority.value,
				label=v.label,
			)
			result[cls._param_name(k)] = schema.model_dump(by_alias=True, exclude_none=True)

		for param, fields, priority, label in cls._normalized_or_groups:
			_, first_lookup = fields[0]
			result[param] = FilterFieldSchema(
				lookups=[first_lookup.value],
				widget="input",
				priority=priority.value,
				label=label,
			).model_dump(by_alias=True, exclude_none=True)

		return result
