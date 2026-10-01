"""common/base_repository.py — hide_deleted / include_deleted и обязательный
super().__init__ у наследников."""

import pytest
from fastapi import HTTPException
from sqlalchemy import or_, true

from bc_fastapi.common.base_repository import BaseRepository

from .helpers import HardItem, SoftItem


async def _seed(session, live=("live-1", "live-2"), deleted=("dead-1",)) -> dict[str, SoftItem]:
	"""Строки через НЕскрывающий репозиторий — как их увидела бы БД."""
	repo = BaseRepository(SoftItem, session)
	items = {}
	for name in live:
		items[name] = await repo.create({"name": name})
	for name in deleted:
		items[name] = await repo.create({"name": name, "is_deleted": True})
	await session.commit()
	return items


def _names(rows) -> set[str]:
	return {r.name for r in rows}


# ── Наследники обязаны вызвать super().__init__ ─────────────────────────────


class TestSuperInitAttacks:
	def test_subclass_without_super_init_fails_on_construction(self):
		class NoSuper(BaseRepository):
			def __init__(self, session):
				self.model = SoftItem
				self.session = session

		with pytest.raises(TypeError, match=r"NoSuper.__init__ must call super\(\).__init__"):
			NoSuper(None)

	def test_forging_the_flag_with_own_dunder_name_fails(self):
		# self.__x в наследнике манглится в _Forger__x — флаг базы не подделать.
		class Forger(BaseRepository):
			def __init__(self, session):
				self.model = SoftItem
				self.session = session
				self.hide_deleted = False
				self.__base_init_done = True

		with pytest.raises(TypeError):
			Forger(None)

	def test_middle_of_chain_without_super_fails(self):
		class Good(BaseRepository):
			def __init__(self, session):
				super().__init__(SoftItem, session)

		class BrokenChild(Good):
			def __init__(self, session):
				self.session = session  # забыл super() — Good.__init__ не вызван

		with pytest.raises(TypeError, match="BrokenChild"):
			BrokenChild(None)

	def test_own_init_error_is_not_masked(self):
		class Explodes(BaseRepository):
			def __init__(self, session):
				raise ValueError("boom")

		with pytest.raises(ValueError, match="boom"):
			Explodes(None)

	def test_hide_deleted_on_model_without_soft_delete_mixin_fails(self):
		with pytest.raises(TypeError, match="SoftDeleteMixin"):
			BaseRepository(HardItem, None, hide_deleted=True)

	def test_hide_deleted_check_also_applies_via_subclass(self):
		class HardRepo(BaseRepository):
			def __init__(self, session):
				super().__init__(HardItem, session, hide_deleted=True)

		with pytest.raises(TypeError, match="SoftDeleteMixin"):
			HardRepo(None)


class TestSuperInitHappy:
	def test_chain_with_super_works(self):
		class A(BaseRepository):
			def __init__(self, model, session):
				super().__init__(model, session, hide_deleted=True)

		class B(A):
			def __init__(self, session):
				super().__init__(SoftItem, session)

		repo = B("s")
		assert (repo.model, repo.session, repo.hide_deleted) == (SoftItem, "s", True)

	def test_subclass_without_own_init_uses_base(self):
		class Plain(BaseRepository):
			pass

		repo = Plain(SoftItem, "s")
		assert repo.hide_deleted is False

	def test_default_is_not_hiding(self):
		assert BaseRepository(SoftItem, None).hide_deleted is False


# ── hide_deleted: удалённое не достаётся НИ ОДНИМ методом выборки ──────────


class TestHideDeletedAttacks:
	async def test_get_by_kwargs(self, session):
		await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)
		assert await repo.get_by(name="dead-1") is None

	async def test_get_by_clause(self, session):
		await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)
		assert await repo.get_by(SoftItem.name == "dead-1") is None

	async def test_asking_for_is_deleted_explicitly_does_not_unhide(self, session):
		# Фильтр is_deleted=True не "перебивает" скрытие — только include_deleted.
		await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)

		assert await repo.get_by(is_deleted=True) is None
		assert await repo.find_all(SoftItem.is_deleted.is_(True)) == []

	async def test_or_true_does_not_unhide(self, session):
		# Скрытие добавляется через AND к условиям вызывающего, а не внутрь них.
		await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)

		rows = await repo.find_all(or_(SoftItem.is_deleted.is_(True), true()))
		assert _names(rows) == {"live-1", "live-2"}

	async def test_get_or_404(self, session):
		await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)
		with pytest.raises(HTTPException) as exc:
			await repo.get_or_404(name="dead-1")
		assert exc.value.status_code == 404

	async def test_exists_by(self, session):
		await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)
		assert await repo.exists_by(name="dead-1") is False
		assert await repo.exists_by(SoftItem.name == "dead-1") is False

	async def test_count(self, session):
		await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)
		assert await repo.count() == 2
		assert await repo.count(SoftItem.name == "dead-1") == 0

	async def test_find_all(self, session):
		await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)
		assert _names(await repo.find_all()) == {"live-1", "live-2"}

	async def test_find_all_with_select_fields(self, session):
		await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)
		rows = await repo.find_all(select_fields=[SoftItem.name])
		assert {r.name for r in rows} == {"live-1", "live-2"}

	async def test_find_paginated_items_and_total(self, session):
		await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)
		page = await repo.find_paginated(limit=10)
		assert _names(page.items) == {"live-1", "live-2"}
		assert page.total_items == 2

	async def test_find_paginated_beyond_last_page_total(self, session):
		# Отдельный путь: пустая страница → total через count().
		await _seed(session, live=("a", "b"), deleted=("x", "y", "z"))
		repo = BaseRepository(SoftItem, session, hide_deleted=True)
		page = await repo.find_paginated(page=5, limit=1)
		assert page.items == []
		assert page.total_items == 2

	async def test_find_paginated_beyond_last_page_total_with_include_deleted(self, session):
		# count() на этом пути не должен второй раз прятать удалённые.
		await _seed(session, live=("a", "b"), deleted=("x", "y", "z"))
		repo = BaseRepository(SoftItem, session, hide_deleted=True)
		page = await repo.find_paginated(page=9, limit=1, include_deleted=True)
		assert page.total_items == 5

	async def test_find_paginated_beyond_last_page_total_only_deleted(self, session):
		await _seed(session, live=("a", "b"), deleted=("x", "y", "z"))
		repo = BaseRepository(SoftItem, session, hide_deleted=True)
		page = await repo.find_paginated(
			SoftItem.is_deleted.is_(True), page=9, limit=1, include_deleted=True
		)
		assert page.total_items == 3

	async def test_fetch_and_fetch_map(self, session):
		items = await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)
		ids = [i.id for i in items.values()]

		rows = await repo.fetch({SoftItem.id: ids}, [SoftItem.name])
		assert {r.name for r in rows} == {"live-1", "live-2"}

		mapping = await repo.fetch_map({SoftItem.id: ids}, SoftItem.name, [SoftItem.id])
		assert set(mapping) == {"live-1", "live-2"}

	async def test_hiding_is_per_instance(self, session):
		await _seed(session)
		hiding = BaseRepository(SoftItem, session, hide_deleted=True)
		plain = BaseRepository(SoftItem, session)

		assert await hiding.get_by(name="dead-1") is None
		assert (await plain.get_by(name="dead-1")) is not None
		assert await hiding.get_by(name="dead-1") is None  # plain ничего не "переключил"


class TestHideDeletedHappy:
	async def test_include_deleted_exposes_in_every_method(self, session):
		await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)

		assert (await repo.get_by(name="dead-1", include_deleted=True)).name == "dead-1"
		assert (await repo.get_or_404(name="dead-1", include_deleted=True)).name == "dead-1"
		assert await repo.exists_by(name="dead-1", include_deleted=True) is True
		assert await repo.count(include_deleted=True) == 3
		assert len(await repo.find_all(include_deleted=True)) == 3
		assert (await repo.find_paginated(include_deleted=True)).total_items == 3

	async def test_not_hiding_repo_sees_deleted(self, session):
		# Модель с SoftDeleteMixin, но репозиторий без hide_deleted (как у users).
		await _seed(session)
		repo = BaseRepository(SoftItem, session)
		assert await repo.count() == 3
		assert (await repo.get_by(name="dead-1")).is_deleted is True

	async def test_update_of_hidden_row_is_possible(self, session):
		items = await _seed(session)
		repo = BaseRepository(SoftItem, session, hide_deleted=True)

		dead = await repo.get_by(name="dead-1", include_deleted=True)
		assert await repo.update(dead, {"is_deleted": False}) is True
		await session.commit()

		assert (await repo.get_by(name="dead-1")).id == items["dead-1"].id
