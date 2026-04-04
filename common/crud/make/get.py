from uuid import UUID

from fastapi import Depends


def _no_scope() -> list:
	return []


def make_get(service_class, response_schema, scope_dep=None):
	_scope_dep = scope_dep or _no_scope

	async def get_item(
		uuid: UUID,
		scope:   list = Depends(_scope_dep),
		service       = Depends(service_class),
	):
		instance = await service.get(uuid, filters=scope)
		return response_schema.model_validate(instance, from_attributes=True)

	get_item.__annotations__["service"] = service_class
	return get_item
