from fastapi import Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from bc_fastapi.common.dto import ListResponse, PaginationMeta
from bc_fastapi.common.security import hash_password
from bc_fastapi.api.di import get_db_session
from bc_fastapi.common.base_service import BaseService
from .repo import UserRepository
from .models import User
from .dto.api import UserRegisterInput
from .dto.internal import UserInDBDict, UserUpdateDict

class UserService(BaseService):
	def __init__(self, session: AsyncSession = Depends(get_db_session)):
		self.session = session
		self.user_repo = UserRepository(session)
  
	async def get_by_external_id(self, external_id: str) -> User | None:
		return await self.user_repo.find_by_external_id(external_id)

	async def user_by_username_or_email(self, username: str | None = None, email: str | None = None ):
		return await self.user_repo.get_by_username_or_email(username, email)

	async def get_user(self, uuid: str, auto_except: bool = True) -> User | None:
		user = await self.user_repo.find_user_by_uuid(uuid)

		if not user and auto_except:
			raise HTTPException(
				status_code=status.HTTP_404_NOT_FOUND,
				detail="The user not found or may be deleted"
			)
	
		return user

	async def get_users_by_ids(self, ids: list[int]) -> list[User]:
		if not ids:
			return []
		return await self.user_repo.find_all(User.id.in_(ids))

	async def get_superusers(self) -> list[User]:
		return await self.user_repo.find_all(User.is_superuser == True)

	async def user_list(self):
		pagination_data = await self.user_repo.find_paginated()

		return ListResponse(
			data=pagination_data.items,
			meta=PaginationMeta(
				total_items=pagination_data.total_items,
				total_pages=pagination_data.total_pages,
				current_page=pagination_data.current_page,
			),
		)

	async def delete_user(self, user: User):
		await self.session.delete(user)
		await self.session.commit()

	async def update_user(self, user: User, data: UserUpdateDict) -> User:
		await self.user_repo.update(user, data)
		await self.session.commit()
		return user

	async def register_user(self, user_data: UserRegisterInput):
		user = await self.user_by_username_or_email(
      		user_data.username, 
    		user_data.email
    	)
  
		if user:
			raise HTTPException(
				status_code=status.HTTP_400_BAD_REQUEST,
				detail="A user with this email or username already exists" 
			)
   
		db_data: UserInDBDict = {
			"email": user_data.email,
			"username": user_data.username,
			"first_name": user_data.first_name,
			"last_name": user_data.last_name,
			"is_superuser": user_data.is_superuser,
			"hashed_password": hash_password(user_data.password),
			"avatar": user_data.avatar,
			"external_id": user_data.external_id,
			"phone": user_data.phone,
		}
     
		return await self.user_repo.create(db_data, True)
