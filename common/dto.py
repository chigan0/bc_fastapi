from typing import Generic, TypeVar

from pydantic import Field

from ..core.enums import ChangeRequestType, ChangeRequestStatus, ReviewVote
from .base_dto import BaseDtoApi

T = TypeVar("T")


class PaginationMeta(BaseDtoApi):
	total_items: int = Field(0, description="Total element count")
	total_pages: int = Field(1, description="Total pages count")
	current_page: int = Field(1, description="Current page")


class ListResponse(BaseDtoApi, Generic[T]):
	data: list[T]
	meta: PaginationMeta


class ChangeRequestPublicBase(BaseDtoApi):
	initiator_uuid: str = Field(..., description="UUID инициатора (Maker)")
	reviewer_uuid: str | None = Field(None, description="UUID проверяющего (Checker)")
	request_type: ChangeRequestType
	status: ChangeRequestStatus
	payload: dict
	rejection_reason: str | None = None


class ChangeRequestPublicCreate(ChangeRequestPublicBase):
	...


class ChangeRequestPublicView(ChangeRequestPublicBase):
	id: int


class ChangeRequestReviewBase(BaseDtoApi):
	reviewer_uuid: str = Field(..., description="UUID проверяющего (Checker)")
	vote: ReviewVote
	comment: str | None = Field(None, max_length=500, description="Комментарий проверяющего (макс. 500 символов)")


class ChangeRequestReviewCreate(ChangeRequestReviewBase):
	...


class ChangeRequestReviewView(ChangeRequestReviewBase):
	id: int
