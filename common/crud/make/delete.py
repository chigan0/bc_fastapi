from uuid import UUID

from fastapi import Depends


def make_delete(service_class, cfg):
    async def delete_item(uuid: UUID, service=Depends(service_class)):
        await service.delete(uuid)

    delete_item.__annotations__["service"] = service_class
    return delete_item
