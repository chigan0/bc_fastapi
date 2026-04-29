from uuid import UUID

from fastapi import Depends, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from bc_fastapi.api.di import get_db_session, storage
from bc_fastapi.common.base_service import BaseService
from bc_fastapi.infrastructure.storage import FileAccept, FileValidator, FileValidationError, MaxFileSize
from bc_fastapi.modules.user.services import UserService
from bc_fastapi.modules.user.dto.api import UserRegisterInput
from bc_fastapi.modules.iam.services import IamService
from .dto.api import RegisterInput, UserUpdateInput, UserBlockInput

avatar_validator = FileValidator(
	accept=[FileAccept.IMAGE_ALL],
	max_size=MaxFileSize("10mb"),
)


class AccountsService(BaseService):
	def __init__(self, session: AsyncSession = Depends(get_db_session)):
		self.session = session
		self.user_service = UserService(session)
		self.iam_service = IamService(session)

	async def _upload_avatar(self, file: UploadFile) -> str:
		data = await file.read()

		try:
			avatar_validator.validate(data, file.content_type)
		except FileValidationError as e:
			raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

		uploaded = await storage.save(
			data=data,
			original_name=file.filename,
			mime_type=file.content_type,
			folder="avatars",
		)
		return storage.public_url(uploaded.storage_path)

	async def register(self, data: RegisterInput):
		user_data = UserRegisterInput(**data.model_dump(exclude={"role_uuids"}))
		user = await self.user_service.register_user(user_data)

		if data.role_uuids:
			await self.iam_service.assign_roles(user.id, data.role_uuids)

		return user

	async def update_avatar(self, user_uuid: UUID, file: UploadFile):
		user = await self.user_service.get_user(user_uuid)
		avatar_url = await self._upload_avatar(file)
		return await self.user_service.update_user(user, {"avatar": avatar_url})

	async def delete_avatar(self, user_uuid: UUID):
		user = await self.user_service.get_user(user_uuid)
		return await self.user_service.update_user(user, {"avatar": None})

	async def update_user(self, user_uuid: UUID, data: UserUpdateInput):
		user = await self.user_service.get_user(user_uuid)
		update_data = data.model_dump(exclude_unset=True)

		if not update_data:
			return user

		return await self.user_service.update_user(user, update_data)

	async def block_user(self, user_uuid: UUID, data: UserBlockInput):
		user = await self.user_service.get_user(user_uuid)
		return await self.user_service.update_user(user, {
			"is_blocked": True,
			"blocked_reason": data.reason,
		})

	async def unblock_user(self, user_uuid: UUID):
		user = await self.user_service.get_user(user_uuid)
		return await self.user_service.update_user(user, {
			"is_blocked": False,
			"blocked_reason": None,
		})

	async def delete_user(self, user_uuid: UUID):
		user = await self.user_service.get_user(user_uuid)
		await self.user_service.delete_user(user)

	async def get_user(self, user_uuid: UUID):
		return await self.user_service.get_user(user_uuid)

	async def get_users_by_permission(self, permission: str, and_superuser: bool = False):
		ids = set(await self.iam_service.get_user_ids_by_permission(permission))

		if and_superuser:
			superusers = await self.user_service.get_superusers()
			ids |= {u.id for u in superusers}

		return await self.user_service.get_users_by_ids(list(ids))

	async def get_user_detail(self, user_uuid: UUID):
		user = await self.user_service.get_user(user_uuid)
		roles = await self.iam_service.get_user_roles(user.id)
		user.roles = roles
		return user

	async def user_list(self):
		return await self.user_service.user_list()

	async def assign_roles(self, user_uuid: UUID, role_uuids: list[UUID]):
		user = await self.user_service.get_user(user_uuid)
		await self.iam_service.assign_roles(user.id, role_uuids)

	async def revoke_roles(self, user_uuid: UUID, role_uuids: list[UUID]):
		user = await self.user_service.get_user(user_uuid)
		await self.iam_service.revoke_roles(user.id, role_uuids)

	async def get_user_roles(self, user_uuid: UUID):
		user = await self.user_service.get_user(user_uuid)
		return await self.iam_service.get_user_roles(user.id)
