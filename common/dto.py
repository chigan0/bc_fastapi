from typing import Generic, TypeVar

from pydantic import BaseModel, Field

from ..core.enums import ChangeRequestType, ChangeRequestStatus, ReviewVote

T = TypeVar("T")


class PaginationMeta(BaseModel):
	total_items: int = Field(0, serialization_alias="totalItems", description="Total element count")
	total_pages: int = Field(1, serialization_alias="totalPages", description="Total pages count")
	current_page: int = Field(1, serialization_alias="currentPage", description="Current page")

	class Config:
		populate_by_name = True


class ListResponse(BaseModel, Generic[T]):
	data: list[T]
	meta: PaginationMeta


class ChangeRequestPublicBase(BaseModel):
	initiator_uuid: str = Field(..., description="UUID инициатора (Maker)")
	reviewer_uuid: str | None = Field(None, description="UUID проверяющего (Checker)")
	request_type: ChangeRequestType
	status: ChangeRequestStatus
	payload: dict
	rejection_reason: str | None = None

	class Config:
		populate_by_name = True


class ChangeRequestPublicCreate(ChangeRequestPublicBase):
	...


class ChangeRequestPublicView(ChangeRequestPublicBase):
	id: int


class ChangeRequestReviewBase(BaseModel):
	# role: str = Field(..., description="Роль проверяющего (Checker)")
	reviewer_uuid: str = Field(..., description="UUID проверяющего (Checker)")
	vote: ReviewVote
	comment: str | None = Field(None, max_length=500, description="Комментарий проверяющего (макс. 500 символов)")


class ChangeRequestReviewCreate(ChangeRequestReviewBase):
	...


class ChangeRequestReviewView(ChangeRequestReviewBase):
	id: int
