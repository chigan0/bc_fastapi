from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable

from bc_fastapi.common.crud.filters import Lookup

if TYPE_CHECKING:
    from bc_fastapi.common.crud.filterset import FilterSet


@dataclass
class RouteConfig:
    """
    Config single CRUD-route.

    Example:
        create_config = RouteConfig(
            dependencies=[Depends(require_auth)],
            summary="Create request",
        )

    Filters (list route):
        list_config = RouteConfig(
            filters={
                "status":   [Lookup.exact],
                "priority": [Lookup.exact, Lookup.gte, Lookup.lte],
                "title":    [Lookup.icontains],
            }
        )

    Ordering (list route):
        list_config = RouteConfig(
            ordering=["created_at", "priority"],
            default_ordering="-created_at",
        )

    Disable route:
        delete_config = RouteConfig(enabled=False)

    Custom logic:
        Override methods in BaseCrudService (like DRF's perform_create/perform_update).
    """
    dependencies: list = field(default_factory=list)
    summary: str | None = None
    enabled: bool = True
    filter_class: type[FilterSet] | None = None
    filters: dict[str, list[Lookup]] | None = None
    ordering: list[str] | None = None
    default_ordering: str = "id"
    page_size: int = 50
    max_page_size: int = 200
    paginated: bool = True
    owner_field: str | None = None
    scope_permission: str | None = None
    list_enrich: Callable | None = None  # dep → (dto, raw) → dto
    get_enrich: Callable | None = None   # dep → (dto, raw) → dto
