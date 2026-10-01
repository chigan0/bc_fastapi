from fastapi import Depends, Query

from bc_fastapi.common.crud.enums import ListSource
from bc_fastapi.common.dto import ListResponse, PaginationMeta


def _no_filters() -> list:
	return []


def _default_ordering() -> list:
	return []


def _no_scope() -> list:
	return []


def _no_enrich():
	return None


def _fetch(service, source: ListSource):
	if source is ListSource.ARCHIVE:
		return service.list_deleted
	return service.list


def make_list(
	service_class,
	response_schema,
	filter_dep=None,
	ordering_dep=None,
	scope_dep=None,
	enrich_dep=None,
	page_size: int = 50,
	max_page_size: int = 200,
	paginated: bool = True,
	source: ListSource = ListSource.ACTIVE,
):
	_filter_dep   = filter_dep or _no_filters
	_ordering_dep = ordering_dep or _default_ordering
	_scope_dep    = scope_dep or _no_scope
	_enrich_dep   = enrich_dep or _no_enrich

	if paginated:
		async def list_items(
			page:      int  = Query(1,  ge=1),
			limit:     int  = Query(page_size, ge=1, le=max_page_size),
			filters:   list = Depends(_filter_dep),
			order_by:  list = Depends(_ordering_dep),
			scope:     list = Depends(_scope_dep),
			enrich          = Depends(_enrich_dep),
			service         = Depends(service_class),
		) -> ListResponse:
			all_filters = filters + scope
			result = await _fetch(service, source)(
				page=page, limit=limit, filters=all_filters, order_by=order_by or "id"
			)
			items = [response_schema.model_validate(i, from_attributes=True) for i in result.items]
			if enrich:
				items = [enrich(dto, raw) for dto, raw in zip(items, result.items)]
			return ListResponse(
				data=items,
				meta=PaginationMeta(
					total_items=result.total_items,
					total_pages=result.total_pages,
					current_page=result.current_page,
				),
			)
	else:
		async def list_items(
			filters:  list = Depends(_filter_dep),
			order_by: list = Depends(_ordering_dep),
			scope:    list = Depends(_scope_dep),
			enrich         = Depends(_enrich_dep),
			service        = Depends(service_class),
		) -> list:
			all_filters = filters + scope
			result = await _fetch(service, source)(
				page=1, limit=10_000, filters=all_filters, order_by=order_by or "id"
			)
			items = [response_schema.model_validate(i, from_attributes=True) for i in result.items]
			if enrich:
				items = [enrich(dto, raw) for dto, raw in zip(items, result.items)]
			return items

	list_items.__annotations__["service"] = service_class
	return list_items
