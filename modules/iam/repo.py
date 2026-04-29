from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bc_fastapi.common.base_repository import BaseRepository
from .models import Permission, Role, user_roles, role_permissions


class PermissionRepository(BaseRepository):
	def __init__(self, session: AsyncSession):
		super().__init__(Permission, session)

	async def get_by_user_id(self, user_id: int) -> list[str]:
		stmt = (
			select(Permission.name)
			.select_from(user_roles)
			.join(role_permissions, role_permissions.c.role_id == user_roles.c.role_id)
			.join(Permission, Permission.id == role_permissions.c.permission_id)
			.where(user_roles.c.user_id == user_id)
			.distinct()
		)
		result = await self.session.execute(stmt)
		return list(result.scalars().all())

	async def get_user_ids_by_permission(self, permission: str) -> list[int]:
		stmt = (
			select(user_roles.c.user_id)
			.join(role_permissions, role_permissions.c.role_id == user_roles.c.role_id)
			.join(Permission, Permission.id == role_permissions.c.permission_id)
			.where(Permission.name == permission)
			.distinct()
		)
		result = await self.session.execute(stmt)
		return list(result.scalars().all())

	async def find_by_uuids(self, uuids: list[UUID]) -> list[Permission]:
		if not uuids:
			return []
		result = await self.session.execute(
			select(Permission).where(Permission.uuid.in_(uuids))
		)
		return list(result.scalars().all())


class RoleRepository(BaseRepository):
	def __init__(self, session: AsyncSession):
		super().__init__(Role, session)

	async def get_user_role_ids(self, user_id: int) -> set[int]:
		result = await self.session.execute(
			select(user_roles.c.role_id).where(user_roles.c.user_id == user_id)
		)
		return set(result.scalars().all())

	async def assign_roles(self, user_id: int, role_ids: list[int]):
		existing = await self.get_user_role_ids(user_id)
		new_ids = [rid for rid in role_ids if rid not in existing]

		if new_ids:
			await self.session.execute(
				user_roles.insert(),
				[{"user_id": user_id, "role_id": rid} for rid in new_ids],
			)

	async def revoke_roles(self, user_id: int, role_ids: list[int]):
		await self.session.execute(
			user_roles.delete().where(
				user_roles.c.user_id == user_id,
				user_roles.c.role_id.in_(role_ids),
			)
		)
