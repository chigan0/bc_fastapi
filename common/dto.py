from typing import Generic, TypeVar

from pydantic import BaseModel, Field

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
