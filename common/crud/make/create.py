from fastapi import Depends


def make_create(service_class, create_schema, response_schema, cfg):
    async def create_item(data, service=Depends(service_class)):
        instance = await service.create(data)
        return response_schema.model_validate(instance, from_attributes=True)

    create_item.__annotations__["data"]    = create_schema
    create_item.__annotations__["service"] = service_class
    return create_item
