from uuid import UUID

from fastapi import Depends


def make_restore(service_class, response_schema):
	async def restore_item(uuid: UUID, service=Depends(service_class)):
		instance = await service.restore(uuid)
		return response_schema.model_validate(instance, from_attributes=True)

	restore_item.__annotations__["service"] = service_class
	return restore_item
