from typing import TypedDict

from .api import UserRegisterInput


class UserUpdateDict(TypedDict, total=False):
	email: str
	username: str | None
	first_name: str | None
	last_name: str | None
	is_superuser: bool
	avatar: str | None


class UserInDBDict(UserUpdateDict):
	hashed_password: str
