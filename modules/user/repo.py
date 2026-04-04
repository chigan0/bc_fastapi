from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bc_fastapi.common.base_repository import BaseRepository
from .models import User

class UserRepository(BaseRepository[User]):
	def __init__(self, session: AsyncSession):
		self.model = User
		self.session = session
  
	async def find_user_by_uuid(self, user_uuid: UUID) -> User | None:
		return await self.get_by(uuid=user_uuid)

	async def get_by_username_or_email(
		self, 
  		username: str | None = None, 
		email: str | None = None
	) -> User | None:
		clauses = []
	 
		if not username and not email:
			raise ValueError("Username or email must be provided")

		if username:
			clauses.append(User.username == username)

		if email:
			clauses.append(User.email == email)

		result = await self.session.execute(select(User).where(or_(*clauses)))
		return result.scalar_one_or_none()

	async def find_by_external_id(self, external_id: str) -> User | None:
		return await self.get_by(external_id=external_id)
