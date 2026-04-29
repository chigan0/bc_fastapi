from uuid import UUID

from fastapi import Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from bc_fastapi.api.di import get_db_session
from bc_fastapi.common.base_service import BaseService
from bc_fastapi.common.crud import BaseCrudService
from .models import Role
from .dto.api import RoleCreate, RoleUpdate
from .repo import PermissionRepository, RoleRepository


class IamService(BaseService):
	def __init__(self, session: AsyncSession = Depends(get_db_session)):
		self.session = session
		self.role_repo = RoleRepository(session)
		self.permission_repo = PermissionRepository(session)

	async def get_user_permissions(self, user_id: int) -> list[str]:
		return await self.permission_repo.get_by_user_id(user_id)

	async def get_user_ids_by_permission(self, permission: str) -> list[int]:
		return await self.permission_repo.get_user_ids_by_permission(permission)

	async def get_user_roles(self, user_id: int) -> list[Role]:
		role_ids = await self.role_repo.get_user_role_ids(user_id)
		if not role_ids:
			return []
		return await self.role_repo.find_all(Role.id.in_(role_ids))

	async def _resolve_roles(self, uuids: list[UUID]) -> list[Role]:
		roles = await self.role_repo.find_all(Role.uuid.in_(uuids))

		if len(roles) != len(uuids):
			found = {r.uuid for r in roles}
			missing = [str(u) for u in uuids if u not in found]
			raise HTTPException(
				status_code=status.HTTP_400_BAD_REQUEST,
				detail=f"Roles not found: {', '.join(missing)}",
			)

		return roles

	async def assign_roles(self, user_id: int, role_uuids: list[UUID]):
		roles = await self._resolve_roles(role_uuids)
		await self.role_repo.assign_roles(user_id, [r.id for r in roles])
		await self.session.commit()

	async def revoke_roles(self, user_id: int, role_uuids: list[UUID]):
		roles = await self._resolve_roles(role_uuids)
		await self.role_repo.revoke_roles(user_id, [r.id for r in roles])
		await self.session.commit()


class RoleService(BaseCrudService[Role, RoleCreate, RoleUpdate]):
	model = Role
	delete_mode = "hard"

	def __init__(self, session: AsyncSession = Depends(get_db_session)):
		super().__init__(session)
		self.role_repo = RoleRepository(session)
		self.permission_repo = PermissionRepository(session)

	async def _check_name_unique(self, name: str, exclude_uuid: UUID | None = None):
		existing = await self.role_repo.get_by(name=name)

		if existing and (exclude_uuid is None or existing.uuid != exclude_uuid):
			raise HTTPException(
				status_code=status.HTTP_409_CONFLICT,
				detail="Role with this name already exists",
			)

	async def _resolve_permissions(self, uuids: list[UUID]):
		permissions = await self.permission_repo.find_by_uuids(uuids)

		if len(permissions) != len(uuids):
			found = {p.uuid for p in permissions}
			missing = [str(u) for u in uuids if u not in found]
			raise HTTPException(
				status_code=status.HTTP_400_BAD_REQUEST,
				detail=f"Permissions not found: {', '.join(missing)}",
			)

		return permissions

	@staticmethod
	def _guard_system(role: Role):
		if role.is_system:
			raise HTTPException(
				status_code=status.HTTP_403_FORBIDDEN,
				detail="System roles cannot be modified",
			)

	async def create(self, data: RoleCreate) -> Role:
		await self._check_name_unique(data.name)
		permissions = await self._resolve_permissions(data.permissions)

		role = Role(
			name=data.name,
			is_system=False,
			permissions=permissions,
		)
		self.session.add(role)
		await self.session.commit()
		await self.session.refresh(role)
		return role

	async def update(self, uuid: UUID, data: RoleUpdate) -> Role:
		role = await self.get(uuid)
		self._guard_system(role)

		if data.name is not None:
			await self._check_name_unique(data.name, exclude_uuid=uuid)
			role.name = data.name

		if data.permissions is not None:
			role.permissions = await self._resolve_permissions(data.permissions)

		await self.session.commit()
		await self.session.refresh(role)

		return role

	async def delete(self, uuid: UUID):
		role = await self.get(uuid)
		self._guard_system(role)
		return await super().delete(uuid)
