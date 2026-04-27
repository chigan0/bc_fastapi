from fastapi import APIRouter, Depends

from bc_fastapi.api.bc_router import BCRouter
from sqlalchemy.ext.asyncio import AsyncSession

from bc_fastapi.api.di import get_db_session
from bc_fastapi.common.crud import CrudRouter
from bc_fastapi.common.crud.router import action
from bc_fastapi.common.crud.dto import RouteConfig
from bc_fastapi.api.deps import RequirePermission
from bc_fastapi.modules.auth.dto import AccessTokenPayload
from .services import RoleService
from .dto.api import RoleCreate, RoleUpdate, RolePublic, PermissionPublic
from .permissions import RolePerms, PermissionPerms
from .repo import PermissionRepository


class RoleRouter(CrudRouter):
    prefix          = "/roles"
    tags            = ["IAM / Roles"]
    service_class   = RoleService
    create_schema   = RoleCreate
    update_schema   = RoleUpdate
    response_schema = RolePublic

    list_config   = RouteConfig(dependencies=[Depends(RequirePermission(RolePerms.VIEW_ALL))])
    get_config    = RouteConfig(dependencies=[Depends(RequirePermission(RolePerms.VIEW))])
    create_config = RouteConfig(dependencies=[Depends(RequirePermission(RolePerms.CREATE))])
    update_config = RouteConfig(dependencies=[Depends(RequirePermission(RolePerms.UPDATE))])
    delete_config = RouteConfig(dependencies=[Depends(RequirePermission(RolePerms.DELETE))])

    @action("/schema/", methods=["GET"], tags=["IAM / Roles"])
    async def schema(self):
        return {
            "create": RoleCreate.model_json_schema(),
            "update": RoleUpdate.model_json_schema(),
            "response": RolePublic.model_json_schema(),
        }


permissions_router = APIRouter(prefix="/permissions", tags=["IAM / Permissions"])


@permissions_router.get("/", response_model=list[PermissionPublic])
async def list_permissions(
    session: AsyncSession = Depends(get_db_session),
    _: AccessTokenPayload = Depends(RequirePermission(PermissionPerms.VIEW_ALL)),
):
    repo = PermissionRepository(session)
    return await repo.find_all()


module_router = BCRouter(name="iam")
module_router.include_router(RoleRouter().build())
module_router.include_router(permissions_router)
