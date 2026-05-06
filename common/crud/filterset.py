from __future__ import annotations

from enum import Enum

from bc_fastapi.common.crud.enums import Lookup
from bc_fastapi.common.crud.filters import build_filter_dependency
from bc_fastapi.common.enums import LabeledEnum

_RANGE_LOOKUPS = {Lookup.gt, Lookup.gte, Lookup.lt, Lookup.lte}


def _detect_widget(field: FilterField) -> str:
    if field.choices is not None:
        return "select"
    if field.source is not None:
        return "async-select"
    if _RANGE_LOOKUPS & set(field.lookups):
        return "range"
    return "input"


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
    def __init__(
        self,
        lookups: list[Lookup],
        field: str | None = None,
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

        self.lookups = lookups
        self.field = field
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

    @classmethod
    def fields(cls) -> dict[str, FilterField]:
        return {k: v for k, v in vars(cls).items() if isinstance(v, FilterField)}

    @classmethod
    def as_dependency(cls, model):
        """Returns a FastAPI dependency bound to the given SQLAlchemy model."""
        filters_dict = {
            (v.field or k): v.lookups
            for k, v in cls.fields().items()
        }
        return build_filter_dependency(model, filters_dict)

    @classmethod
    def options_schema(cls) -> dict:
        result = {}
        for k, v in cls.fields().items():
            param_key = k.replace("__", "_")  # facility__uuid → facility_uuid (actual query param name)
            entry: dict = {"lookups": [l.value for l in v.lookups]}

            if v.choices is not None:
                if isinstance(v.choices, type) and issubclass(v.choices, LabeledEnum):
                    entry["choices"] = [{"value": c.value, "label": c.label} for c in v.choices]
                elif isinstance(v.choices, type) and issubclass(v.choices, Enum):
                    entry["choices"] = [{"value": c.value} for c in v.choices]
                else:
                    entry["choices"] = [
                        c if isinstance(c, dict) else {"value": c}
                        for c in v.choices
                    ]
                entry["value_key"] = "value"
                entry["label_key"] = "label"

            if v.source is not None:
                entry["source"] = v.source
                entry["value_key"] = v.value_key
                entry["label_key"] = v.label_key

            entry["widget"] = v.widget or _detect_widget(v)

            result[param_key] = entry
        return result
