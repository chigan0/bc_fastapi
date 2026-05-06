from uuid import UUID

from fastapi import Depends


def _no_scope() -> list:
	return []


def _no_enrich():
	return None


def make_get(service_class, response_schema, scope_dep=None, enrich_dep=None):
	_scope_dep  = scope_dep or _no_scope
	_enrich_dep = enrich_dep or _no_enrich

	async def get_item(
		uuid: UUID,
		scope:   list = Depends(_scope_dep),
		enrich        = Depends(_enrich_dep),
		service       = Depends(service_class),
	):
		instance = await service.get(uuid, filters=scope)
		dto = response_schema.model_validate(instance, from_attributes=True)
		if enrich:
			dto = enrich(dto, instance)
		return dto

	get_item.__annotations__["service"] = service_class
	return get_item
