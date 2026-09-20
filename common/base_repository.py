from math import ceil
from typing import Type, TypeVar, Generic, List, Any, Optional, Dict
from sqlalchemy.orm.attributes import InstrumentedAttribute

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, exists, asc, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import BooleanClauseList

from bc_fastapi.core.database import Base

ModelType = TypeVar("ModelType", bound=Base)


class PaginatedResponse(BaseModel, Generic[ModelType]):
	current_page: int
	total_items: int
	total_pages: int
	items: List[ModelType]

	model_config = ConfigDict(arbitrary_types_allowed=True)		


class BaseRepository(Generic[ModelType]):
	def __init__(self, model: Type[ModelType], session: AsyncSession):
		self.model = model
		self.session = session

	async def create(self, data: Dict[str, Any], autocommit: bool = False) -> ModelType:
		instance = self.model(**data)
		self.session.add(instance)
		await self.session.flush([instance])

		if autocommit:
			await self.session.commit()
			await self.session.refresh(instance)

		return instance

	async def get_by(
		self,
		*filters: BooleanClauseList,
		options: Optional[List] = None,
		**kwargs: Any,
	) -> Optional[ModelType]:
		kw_filters = [getattr(self.model, key) == value for key, value in kwargs.items()]
		all_filters = list(filters) + kw_filters

		stmt = select(self.model).where(*all_filters)
		
		if options:
			stmt = stmt.options(*options)

		result = await self.session.execute(stmt)

		return result.unique().scalar_one_or_none()

	async def get_or_404(
		self,
		*filters: BooleanClauseList,
		options: Optional[List] = None,
		detail: str = "Не найдено.",
		**kwargs: Any,
	) -> ModelType:
		instance = await self.get_by(*filters, options=options, **kwargs)

		if not instance:
			raise HTTPException(status_code=404, detail=detail)

		return instance

	async def exists_by(self, *filters: BooleanClauseList, **kwargs: Any) -> bool:
		kw_filters = [getattr(self.model, key) == value for key, value in kwargs.items()]
		all_filters = list(filters) + kw_filters

		stmt = select(exists().where(*all_filters))
		return await self.session.scalar(stmt)

	async def count(self, *where_clauses: Any) -> int:
		query = select(func.count()).select_from(self.model)

		if where_clauses:
			query = query.where(*where_clauses)

		result = await self.session.execute(query)

		return result.scalar_one()

	async def find_all(
		self,
		*filters: BooleanClauseList,
		select_fields: Optional[List] = None,
		options: Optional[List] = None,
		offset: Optional[int] = None,
		limit: Optional[int] = None,
		order_by: str | List = "id",
	) -> List[ModelType]:

		if select_fields:
			query = select(*select_fields)

		else:
			query = select(self.model)

		if options:
			query = query.options(*options)

		if filters:
			query = query.where(*filters)

		# order_by: строка (обратная совместимость) или список clause-ов
		if isinstance(order_by, list) and order_by:
			query = query.order_by(*order_by)
		else:
			query = query.order_by(asc(getattr(self.model, order_by if isinstance(order_by, str) else "id")))

		if offset is not None:
			query = query.offset(offset)

		if limit is not None:
			query = query.limit(limit)

		result = await self.session.execute(query)

		if select_fields:
			return result.all()

		else:
			return result.unique().scalars().all()

	async def find_paginated(
		self,
		*where_clauses: BooleanClauseList,
		page: int = 1,
		limit: int = 50,
		select_fields: Optional[List] = None,
		options: Optional[List] = None,
		order_by: str | List = "id",
	) -> PaginatedResponse[ModelType]:
		offset = (max(1, page) - 1) * limit
		count_col = func.count().over().label("_total_count")

		if select_fields:
			query = select(*select_fields, count_col)
		else:
			query = select(self.model, count_col)

		if options:
			query = query.options(*options)
		if where_clauses:
			query = query.where(*where_clauses)

		if isinstance(order_by, list) and order_by:
			query = query.order_by(*order_by)
		else:
			query = query.order_by(
				asc(getattr(self.model, order_by if isinstance(order_by, str) else "id"))
			)

		result = await self.session.execute(query.offset(offset).limit(limit))
		rows = result.unique().all()

		if not rows:
			if offset > 0:
				# Page beyond last: return correct metadata via single count query
				total_items = await self.count(*where_clauses)
				total_pages = ceil(total_items / limit) if limit > 0 else 1
				return PaginatedResponse(
					total_items=total_items, current_page=page, total_pages=total_pages, items=[]
				)
			return PaginatedResponse(total_items=0, current_page=page, total_pages=0, items=[])

		total_items = rows[0]._total_count
		total_pages = ceil(total_items / limit) if limit > 0 else 1

		if select_fields:
			items = [row[: len(select_fields)] for row in rows]
		else:
			items = [row[0] for row in rows]

		return PaginatedResponse(
			current_page=page,
			total_items=total_items,
			total_pages=total_pages,
			items=items,
		)

	async def robust_get_or_create(
		self, defaults: Optional[Dict[str, Any]] = None, **kwargs: Any
	) -> tuple[ModelType, bool]:
		stmt = select(self.model).filter_by(**kwargs)
		result = await self.session.execute(stmt)
		instance = result.scalar_one_or_none()

		if instance:
			return instance, False

		try:
			# SAVEPOINT — откат только до точки сохранения,
			# основная транзакция сессии не затрагивается
			async with self.session.begin_nested():
				params = {**kwargs, **(defaults or {})}
				instance = self.model(**params)
				self.session.add(instance)

			await self.session.refresh(instance)
			return instance, True

		except IntegrityError:
			# Гонка: другой запрос успел создать запись раньше.
			# begin_nested() сам откатил SAVEPOINT — сессия чистая.
			result = await self.session.execute(stmt)
			instance = result.scalar_one()
			return instance, False

	async def _fetch_rows(
		self,
		by: Dict[InstrumentedAttribute, Any],
		fields: List[InstrumentedAttribute],
	) -> List[Any]:
		filters = [
			col.in_(val) if isinstance(val, (list, tuple)) else col == val
			for col, val in by.items()
		]
		return await self.find_all(*filters, select_fields=fields)

	async def fetch(
		self,
		by: Dict[InstrumentedAttribute, Any],
		fields: List[InstrumentedAttribute],
	) -> List[Any]:
		return await self._fetch_rows(by, fields)

	async def fetch_map(
		self,
		by: Dict[InstrumentedAttribute, Any],
		key: InstrumentedAttribute,
		fields: List[InstrumentedAttribute],
		schema: Type[BaseModel] | None = None,
	) -> Dict[Any, Any]:
		all_fields = [key] + [f for f in fields if f is not key]
		rows = await self._fetch_rows(by, all_fields)
		key_name = key.key
		result = {}
		for row in rows:
			k = getattr(row, key_name)
			data = {f.key: getattr(row, f.key) for f in fields}
			result[k] = schema(**{key_name: k, **data}) if schema else data
		return result

	async def update(self, db_instance: Base, update_data: dict) -> bool:
		is_dirty = False

		for key, value in update_data.items():
			old_value = getattr(db_instance, key, None)

			if old_value != value:
				setattr(db_instance, key, value)
				is_dirty = True

		if is_dirty:
			self.session.add(db_instance)

		return is_dirty
