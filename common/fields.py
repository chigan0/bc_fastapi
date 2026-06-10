from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import Field
from pydantic.fields import FieldInfo

from bc_fastapi.common.enums import LabeledEnum


class BCComponent(StrEnum):
	INPUT       = "input"
	PASSWORD    = "password"
	NUMBER      = "number"
	CHECKBOX    = "checkbox"
	SELECT      = "select"
	MULTISELECT = "multiselect"
	TEXTAREA    = "textarea"
	DATE        = "date"
	DATETIME    = "datetime"
	FILE        = "file"


_AUTO_COMPONENT: dict[str, BCComponent] = {
	"array":   BCComponent.MULTISELECT,
	"boolean": BCComponent.CHECKBOX,
	"integer": BCComponent.NUMBER,
	"number":  BCComponent.NUMBER,
	"string":  BCComponent.INPUT,
}


def _resolve_choices(choices: type[LabeledEnum]) -> list[dict]:
	return [{"value": c.value, "label": c.label} for c in choices]


def _make_schema_extra(
	component: BCComponent | None,
	source: str | None,
	label_field: str,
	value_field: str,
	search_param: str,
	label: str | None,
	placeholder: str | None,
	order: int | None,
	hidden: bool,
	readonly: bool,
	choices: type[LabeledEnum] | None,
) -> callable:
	resolved_choices = _resolve_choices(choices) if choices is not None else None

	def schema_extra(schema: dict) -> None:
		if component:
			resolved = component
		elif schema.get("format") == "uuid":
			resolved = BCComponent.SELECT
		else:
			resolved = _AUTO_COMPONENT.get(schema.get("type", "string"), BCComponent.INPUT)

		schema["x-component"] = resolved

		if source:
			schema["x-source"]        = source
			schema["x-label-field"]   = label_field
			schema["x-value-field"]   = value_field
			schema["x-search-param"]  = search_param

		if resolved_choices is not None:
			schema["x-options"] = resolved_choices

		if label is not None:
			schema["x-label"] = label

		if placeholder is not None:
			schema["x-placeholder"] = placeholder

		if order is not None:
			schema["x-order"] = order

		if hidden:
			schema["x-hidden"] = True
		if readonly:
			schema["x-readonly"] = True

	return schema_extra


def bc_field(
	*,
	component: BCComponent | None = None,
	source: str | None = None,
	label_field: str = "name",
	value_field: str = "uuid",
	search_param: str = "search",
	label: str | None = None,
	placeholder: str | None = None,
	order: int | None = None,
	hidden: bool = False,
	readonly: bool = False,
	choices: type[LabeledEnum] | None = None,
	default: Any = ...,
	**kwargs,
) -> FieldInfo:
	return Field(
		default,
		json_schema_extra=_make_schema_extra(
			component, source, label_field, value_field, search_param,
			label, placeholder, order, hidden, readonly, choices,
		),
		**kwargs,
	)
