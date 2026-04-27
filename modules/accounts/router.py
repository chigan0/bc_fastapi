from uuid import UUID

from starlette import status
from fastapi import APIRouter, Depends, UploadFile, File

from bc_fastapi.api.bc_router import BCRouter

from bc_fastapi.common.dto import ListResponse
from bc_fastapi.api.di import auth_manager
from bc_fastapi.api.deps import RequirePermission
from bc_fastapi.modules.auth.dto import AccessTokenPayload
from .services import AccountsService
from bc_fastapi.modules.user.dto.api import UserPublic, UserMe, UserAdmin, UserDetail
from bc_fastapi.modules.iam.dto.api import RolePublic
from .dto.api import RegisterInput, UserUpdateInput, UserBlockInput, UserRoleAssign, UserRoleRevoke
from .permissions import UserPerms


router = APIRouter(prefix="/accounts", tags=["Accounts"])


@router.get("/me/", response_model=UserMe)
async def me(
    service: AccountsService = Depends(),
    token: AccessTokenPayload = Depends(auth_manager.require_access_token),
):
    user = await service.get_user(token["sub"])
    user.permissions = token.get("permissions", [])
    return user


@router.patch("/me/avatar/", response_model=UserPublic)
async def upload_avatar(
    file: UploadFile = File(...),
    service: AccountsService = Depends(),
    token: AccessTokenPayload = Depends(auth_manager.require_access_token),
):
    return await service.update_avatar(token["sub"], file)


@router.delete("/me/avatar/", status_code=status.HTTP_204_NO_CONTENT)
async def delete_avatar(
    service: AccountsService = Depends(),
    token: AccessTokenPayload = Depends(auth_manager.require_access_token),
):
    await service.delete_avatar(token["sub"])


@router.post("/register/", response_model=UserAdmin, status_code=status.HTTP_201_CREATED)
async def register(
    data: RegisterInput,
    service: AccountsService = Depends(),
    _: AccessTokenPayload = Depends(RequirePermission(UserPerms.CREATE)),
):
    return await service.register(data)


@router.get("/users/", response_model=ListResponse[UserAdmin])
async def user_list(
    service: AccountsService = Depends(),
    _: AccessTokenPayload = Depends(RequirePermission(UserPerms.VIEW_ALL)),
):
    return await service.user_list()


@router.get("/users/{user_uuid}/", response_model=UserDetail)
async def user_detail(
    user_uuid: UUID,
    service: AccountsService = Depends(),
    _: AccessTokenPayload = Depends(RequirePermission(UserPerms.VIEW)),
):
    return await service.get_user_detail(user_uuid)


@router.patch("/users/{user_uuid}/", response_model=UserAdmin)
async def update_user(
    user_uuid: UUID,
    data: UserUpdateInput,
    service: AccountsService = Depends(),
    _: AccessTokenPayload = Depends(RequirePermission(UserPerms.UPDATE)),
):
    return await service.update_user(user_uuid, data)


@router.patch("/users/{user_uuid}/block/", response_model=UserAdmin)
async def block_user(
    user_uuid: UUID,
    data: UserBlockInput,
    service: AccountsService = Depends(),
    _: AccessTokenPayload = Depends(RequirePermission(UserPerms.BLOCK)),
):
    return await service.block_user(user_uuid, data)


@router.patch("/users/{user_uuid}/unblock/", response_model=UserAdmin)
async def unblock_user(
    user_uuid: UUID,
    service: AccountsService = Depends(),
    _: AccessTokenPayload = Depends(RequirePermission(UserPerms.BLOCK)),
):
    return await service.unblock_user(user_uuid)


@router.delete("/users/{user_uuid}/", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_uuid: UUID,
    service: AccountsService = Depends(),
    _: AccessTokenPayload = Depends(RequirePermission(UserPerms.DELETE)),
):
    await service.delete_user(user_uuid)


@router.get("/users/{user_uuid}/roles/", response_model=list[RolePublic])
async def user_roles(
    user_uuid: UUID,
    service: AccountsService = Depends(),
    _: AccessTokenPayload = Depends(RequirePermission(UserPerms.VIEW_ROLES)),
):
    return await service.get_user_roles(user_uuid)


@router.post("/assign-roles/", status_code=status.HTTP_204_NO_CONTENT)
async def assign_roles(
    data: UserRoleAssign,
    service: AccountsService = Depends(),
    _: AccessTokenPayload = Depends(RequirePermission(UserPerms.ASSIGN_ROLE)),
):
    await service.assign_roles(data.user_uuid, data.role_uuids)


@router.post("/revoke-roles/", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_roles(
    data: UserRoleRevoke,
    service: AccountsService = Depends(),
    _: AccessTokenPayload = Depends(RequirePermission(UserPerms.REVOKE_ROLE)),
):
    await service.revoke_roles(data.user_uuid, data.role_uuids)


module_router = BCRouter(name="accounts")
module_router.include_router(router)
