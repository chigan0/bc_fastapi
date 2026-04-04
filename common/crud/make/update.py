from uuid import UUID

from fastapi import Depends


def make_update(service_class, update_schema, response_schema, cfg):
    async def update_item(uuid: UUID, data, service=Depends(service_class)):
        instance = await service.update(uuid, data)
        return response_schema.model_validate(instance, from_attributes=True)

    update_item.__annotations__["data"]    = update_schema
    update_item.__annotations__["service"] = service_class
    return update_item
