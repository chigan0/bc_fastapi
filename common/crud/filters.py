from __future__ import annotations
from typing import Optional

from fastapi import Depends, HTTPException, Query
from pydantic import create_model
from sqlalchemy import asc, desc, or_

from .enums import Lookup, LOOKUP_OPS
from .utils import validate_model_fields, resolve_filter_field


# ── Filters ───────────────────────────────────────────────────────────


def build_filter_dependency(model, filters: dict[str, list[Lookup]], param_overrides: dict[str, str] | None = None):
	"""
	Build a FastAPI dependency from model + filters dict.

	Supports relationship traversal via '__':
	    filters={"facility__uuid": [Lookup.exact]}
	    → query param ?facilityUuid=<UUID>
	    → clause: Model.facility.has(Facility.uuid == val)

	param_overrides: optional mapping field_name → query param name (e.g. camelCase).
	"""
	validate_model_fields(model, filters.keys(), context="Filter")

	for field_name, lookups in filters.items():
		for lookup in lookups:
			if lookup not in LOOKUP_OPS:
				raise ValueError(
					f"Filter error: unknown lookup '{lookup}' "
					f"for field '{model.__name__}.{field_name}'"
				)

	# Resolve each filter field (simple or relationship traversal)
	resolved: dict[str, tuple] = {}
	for field_name, lookups in filters.items():
		py_type, clause_builder = resolve_filter_field(model, field_name)
		resolved[field_name] = (py_type, clause_builder, lookups)

	_overrides = param_overrides or {}

	def _base(field_name: str) -> str:
		return _overrides.get(field_name, field_name.replace("__", "_"))

	# Build Pydantic fields: {param_name: (Optional[type], Query(None))}
	schema_fields: dict = {}

	for field_name, (py_type, _, lookups) in resolved.items():
		param_base = _base(field_name)
		for lookup in lookups:
			param = param_base if (lookup == Lookup.exact or len(lookups) == 1) else f"{param_base}__{lookup.value}"
			schema_fields[param] = (Optional[py_type], Query(None))

	schema = create_model(f"{model.__name__}FilterSchema", **schema_fields)

	def _dependency(params=Depends(schema)):
		clauses = []

		for field_name, (_, clause_builder, lookups) in resolved.items():
			param_base = _base(field_name)

			for lookup in lookups:
				param = param_base if (lookup == Lookup.exact or len(lookups) == 1) else f"{param_base}__{lookup.value}"
				val = getattr(params, param)

				if val is not None:
					if clause_builder:
						# Relationship traversal
						clauses.append(clause_builder(val, LOOKUP_OPS[lookup]))
					else:
						# Simple column filter
						col_attr = getattr(model, field_name)
						clauses.append(LOOKUP_OPS[lookup](col_attr, val))

		return clauses

	return _dependency


# ── Or Groups ─────────────────────────────────────────────────────────


def build_or_group_dependency(model, param: str, fields: list[tuple[str, Lookup]]):
	"""
	Build a FastAPI dependency for a BcOrGroup.
	Receives pre-normalized (field_name, Lookup) pairs from FilterSet.as_dependency.
	"""
	resolved = [
		(field_name, resolve_filter_field(model, field_name)[1], LOOKUP_OPS[lookup])
		for field_name, lookup in fields
	]

	def _dependency(value: Optional[str] = Query(None, alias=param)):
		if value is None:
			return None
		clauses = []
		for field_name, clause_builder, lookup_op in resolved:
			if clause_builder:
				clauses.append(clause_builder(value, lookup_op))
			else:
				clauses.append(lookup_op(getattr(model, field_name), value))
		return or_(*clauses)

	return _dependency


# ── Ordering ──────────────────────────────────────────────────────────


def _parse_ordering(raw: str, model, allowed: set[str]) -> list:
	"""
	Parse DRF-style ordering string into SQLAlchemy order_by clauses.

	"-priority"            → [desc(model.priority)]
	"created_at,-priority" → [asc(model.created_at), desc(model.priority)]
	"""
	clauses = []
	for part in raw.split(","):
		part = part.strip()
		if not part:
			continue

		if part.startswith("-"):
			direction = desc
			field_name = part[1:]
		else:
			direction = asc
			field_name = part

		if field_name not in allowed:
			raise HTTPException(
				status_code=400,
				detail=f"Ordering by '{field_name}' is not allowed. "
					f"Allowed: {', '.join(sorted(allowed))}",
			)

		clauses.append(direction(getattr(model, field_name)))
	return clauses


def build_ordering_dependency(model, allowed_fields: list[str], default: str = "id"):
	"""
	Build a FastAPI dependency for ordering.

	Returns a callable that parses ?ordering= query param
	into a list of SQLAlchemy order_by clauses.
	"""
	validate_model_fields(model, allowed_fields, context="Ordering")
	allowed_set = set(allowed_fields)

	def _dependency(ordering: str = Query(default, description=f"Allowed: {', '.join(allowed_fields)}")):
		return _parse_ordering(ordering, model, allowed_set)

	return _dependency
