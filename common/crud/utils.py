from sqlalchemy.orm import RelationshipProperty

from bc_fastapi.common.security.permissions import permission_matches, granted_permissions


def validate_model_fields(model, field_names, context: str = "Config") -> None:
	"""
	Check that all field_names exist on the SQLAlchemy model. Raises at startup.
	Supports relationship traversal via '__' (e.g. 'facility__uuid').
	"""
	model_name = model.__name__

	for name in field_names:
		if "__" in name:
			_resolve_relationship_chain(model, name, context)

		elif not hasattr(model, name):
			raise AttributeError(
				f"{context}: model '{model_name}' has no field '{name}'"
			)


def python_type_from_column(model, field_name: str) -> type:
	"""Extract Python type from a SQLAlchemy mapped attribute."""
	try:
		attr = getattr(model, field_name)
		return attr.property.columns[0].type.python_type
	except (AttributeError, NotImplementedError):
		return str


def _resolve_relationship_chain(model, field_path: str, context: str = "Filter"):
	"""
	Resolve 'facility__uuid' → (relationship chain, target column).
	Returns (current_model, parts) where parts[-1] is the final field.

	Validates that each step is a valid relationship, and the last step is a column.
	"""
	parts = field_path.split("__")
	current_model = model

	for i, part in enumerate(parts[:-1]):
		attr = getattr(current_model, part, None)
		if attr is None:
			raise AttributeError(
				f"{context}: model '{current_model.__name__}' has no attribute '{part}' "
				f"(resolving '{field_path}')"
			)

		prop = attr.property
		if not isinstance(prop, RelationshipProperty):
			raise AttributeError(
				f"{context}: '{current_model.__name__}.{part}' is not a relationship "
				f"(resolving '{field_path}')"
			)

		current_model = prop.mapper.class_

	final_field = parts[-1]
	if not hasattr(current_model, final_field):
		raise AttributeError(
			f"{context}: model '{current_model.__name__}' has no field '{final_field}' "
			f"(resolving '{field_path}')"
		)

	return current_model, parts


def resolve_filter_field(model, field_path: str):
	"""
	Resolve a '__' separated field path into components for filtering.

	Returns:
		- py_type: Python type of the target column (for query param schema)
		- clause_builder: callable(val) → SQLAlchemy where clause
	"""
	if "__" not in field_path:
		return (
			python_type_from_column(model, field_path),
			None,  # simple field, no special clause builder
		)

	target_model, parts = _resolve_relationship_chain(model, field_path)
	final_field = parts[-1]
	py_type = python_type_from_column(target_model, final_field)

	def clause_builder(val, lookup_op):
		"""Build nested .has()/.any() chain for relationship traversal."""
		target_col = getattr(target_model, final_field)
		clause = lookup_op(target_col, val)

		# Collect the relationship hops from the root model outwards...
		hops = []
		current = model
		for part in parts[:-1]:
			rel_attr = getattr(current, part)
			hops.append(rel_attr)
			current = rel_attr.property.mapper.class_

		# ...then wrap from the LAST hop to the first, so the outermost
		# condition is on the root model: A.b.any(B.c.has(C.col == val)).
		# Wrapping in forward order produced B.c.has(A.b.any(...)) for 2+ hops —
		# a condition not bound to the filtered row, true for almost every row.
		# .any() for collection relationships (uselist=True), .has() for scalar.
		for rel_attr in reversed(hops):
			clause = rel_attr.any(clause) if rel_attr.property.uselist else rel_attr.has(clause)

		return clause

	return py_type, clause_builder


def has_scope_permission(token: dict, scope_permission: str) -> bool:
	"""Check if token holder has the scope permission (or its wildcard) or is superuser."""
	user_perms, wildcard_enabled = granted_permissions(token)
	return token.get("is_superuser") is True or permission_matches(scope_permission, user_perms, wildcard_enabled)
