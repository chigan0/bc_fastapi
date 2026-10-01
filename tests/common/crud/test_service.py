"""common/crud/service.py — DeleteMode, скрытие удалённых, архив/restore,
409 при конфликте с архивом, хуки before_soft_delete/after_restore."""

from uuid import uuid4

import pytest
from fastapi import HTTPException

from bc_fastapi.common.base_repository import BaseRepository
from bc_fastapi.common.crud import BaseCrudService
from bc_fastapi.common.crud.enums import DeleteMode
from bc_fastapi.common.crud.service import ARCHIVED_CONFLICT_DETAIL, UNIQUE_CONFLICT_DETAIL

from ..helpers import (
	HardItem,
	HardItemCreate,
	HardItemService,
	ItemCreate,
	ItemUpdate,
	SoftItem,
	SoftItemService,
)


async def _create(service, **fields) -> SoftItem:
	return await service.create(ItemCreate(**fields))


async def _deleted(service, **fields) -> SoftItem:
	item = await _create(service, **fields)
	await service.delete(item.uuid)
	return item


async def _row(session_factory, model, uuid):
	"""Состояние строки глазами ДРУГОЙ сессии — что реально закоммичено."""
	async with session_factory() as other:
		return await BaseRepository(model, other).get_by(uuid=uuid)


def _status(exc: pytest.ExceptionInfo) -> int:
	return exc.value.status_code


# ── Объявление класса ───────────────────────────────────────────────────────


class TestDeclarationAttacks:
	def test_missing_delete_mode_fails_at_class_definition(self):
		with pytest.raises(TypeError, match="delete_mode must be declared"):
			class _S(BaseCrudService[SoftItem, ItemCreate, ItemUpdate]):
				model = SoftItem

	@pytest.mark.parametrize("mode", ["soft", "hard", True, None, 1])
	def test_non_enum_delete_mode_fails(self, mode):
		# "soft" == DeleteMode.SOFT (str-enum), но сырая строка — не объявление.
		with pytest.raises(TypeError, match="delete_mode must be declared"):
			class _S(BaseCrudService[SoftItem, ItemCreate, ItemUpdate]):
				model = SoftItem
				delete_mode = mode

	def test_soft_on_model_without_mixin_fails(self):
		with pytest.raises(TypeError, match="SoftDeleteMixin"):
			class _S(BaseCrudService[HardItem, HardItemCreate, HardItemCreate]):
				model = HardItem
				delete_mode = DeleteMode.SOFT

	def test_repository_class_with_incompatible_init_fails_loudly(self, session):
		# Репозиторий со своей сигнатурой не может молча потерять hide_deleted.
		class SessionOnlyRepo(BaseRepository):
			def __init__(self, session):
				super().__init__(SoftItem, session)

		class _S(BaseCrudService[SoftItem, ItemCreate, ItemUpdate]):
			model = SoftItem
			delete_mode = DeleteMode.SOFT
			repository_class = SessionOnlyRepo

		with pytest.raises(TypeError):
			_S(session)


class TestDeclarationHappy:
	def test_soft_service_repo_hides_deleted(self, session):
		assert SoftItemService(session).repo.hide_deleted is True

	def test_hard_service_repo_does_not_hide(self, session):
		assert HardItemService(session).repo.hide_deleted is False

	def test_hard_on_soft_delete_model_is_allowed(self, session):
		class _S(BaseCrudService[SoftItem, ItemCreate, ItemUpdate]):
			model = SoftItem
			delete_mode = DeleteMode.HARD

		assert _S(session).repo.hide_deleted is False

	def test_custom_repository_class_gets_hide_flag(self, session):
		class ItemRepo(BaseRepository[SoftItem]):
			pass

		class _S(BaseCrudService[SoftItem, ItemCreate, ItemUpdate]):
			model = SoftItem
			delete_mode = DeleteMode.SOFT
			repository_class = ItemRepo

		repo = _S(session).repo
		assert type(repo) is ItemRepo
		assert repo.hide_deleted is True

	def test_delete_mode_is_inherited_from_declared_parent(self):
		class Child(SoftItemService):
			pass

		assert Child.delete_mode is DeleteMode.SOFT


class TestUniqueKeySets:
	def test_finds_every_kind_of_unique(self):
		# unique-индекс (name, uuid), unique-колонка (code), составной
		# constraint (grp, slot), атрибут с другим именем колонки (label),
		# явный Index(unique=True) без unique на колонке (ref).
		assert set(SoftItemService._unique_key_sets()) == {
			("uuid",), ("name",), ("code",), ("label",), ("grp", "slot"), ("ref",),
		}

	def test_uses_mapper_attribute_not_column_name(self):
		keys = {k for ks in SoftItemService._unique_key_sets() for k in ks}
		assert "label" in keys
		assert "label_col" not in keys

	def test_no_duplicates(self):
		sets = SoftItemService._unique_key_sets()
		assert len(sets) == len(set(sets))

	def test_hard_model(self):
		assert set(HardItemService._unique_key_sets()) == {("uuid",), ("name",)}


# ── Удалённое не видно через сервис ─────────────────────────────────────────


class TestSoftDeleteAttacks:
	async def test_get_deleted_uuid_is_404(self, session):
		service = SoftItemService(session)
		item = await _deleted(service, name="a")

		with pytest.raises(HTTPException) as exc:
			await service.get(item.uuid)
		assert _status(exc) == 404

	async def test_update_deleted_is_404_and_changes_nothing(self, session, session_factory):
		service = SoftItemService(session)
		item = await _deleted(service, name="a", note="old")

		with pytest.raises(HTTPException) as exc:
			await service.update(item.uuid, ItemUpdate(note="hacked"))
		assert _status(exc) == 404
		assert (await _row(session_factory, SoftItem, item.uuid)).note == "old"

	async def test_delete_twice_is_404_and_keeps_first_deleted_at(self, session, session_factory):
		service = SoftItemService(session)
		item = await _deleted(service, name="a")
		first = (await _row(session_factory, SoftItem, item.uuid)).deleted_at

		with pytest.raises(HTTPException) as exc:
			await service.delete(item.uuid)
		assert _status(exc) == 404
		assert (await _row(session_factory, SoftItem, item.uuid)).deleted_at == first

	async def test_list_excludes_deleted_from_items_and_total(self, session):
		service = SoftItemService(session)
		await _create(service, name="live")
		await _deleted(service, name="dead")

		page = await service.list()
		assert [i.name for i in page.items] == ["live"]
		assert page.total_items == 1

	async def test_list_filter_cannot_reach_deleted(self, session):
		service = SoftItemService(session)
		await _deleted(service, name="dead")

		page = await service.list(filters=[SoftItem.is_deleted.is_(True)])
		assert page.items == []

	async def test_get_with_filter_on_is_deleted_cannot_reach_deleted(self, session):
		service = SoftItemService(session)
		item = await _deleted(service, name="dead")

		with pytest.raises(HTTPException):
			await service.get(item.uuid, filters=[SoftItem.is_deleted.is_(True)])


class TestSoftDeleteHappy:
	async def test_soft_delete_keeps_row_with_deleted_at(self, session, session_factory):
		service = SoftItemService(session)
		item = await _deleted(service, name="a")

		row = await _row(session_factory, SoftItem, item.uuid)
		assert row.is_deleted is True
		assert row.deleted_at is not None

	async def test_hard_delete_removes_row(self, session, session_factory):
		service = HardItemService(session)
		item = await service.create(HardItemCreate(name="a"))
		await service.delete(item.uuid)

		assert await _row(session_factory, HardItem, item.uuid) is None


# ── Архив и восстановление ──────────────────────────────────────────────────


class TestArchiveAttacks:
	async def test_archive_never_contains_live(self, session):
		service = SoftItemService(session)
		await _create(service, name="live")
		await _deleted(service, name="dead")

		page = await service.list_deleted(filters=[SoftItem.is_deleted.is_(False)])
		assert page.items == []

	async def test_get_deleted_of_live_is_404(self, session):
		service = SoftItemService(session)
		item = await _create(service, name="live")

		with pytest.raises(HTTPException) as exc:
			await service.get_deleted(item.uuid)
		assert _status(exc) == 404

	async def test_restore_live_is_404_and_changes_nothing(self, session, session_factory):
		service = SoftItemService(session)
		item = await _create(service, name="live")

		with pytest.raises(HTTPException) as exc:
			await service.restore(item.uuid)
		assert _status(exc) == 404
		assert (await _row(session_factory, SoftItem, item.uuid)).is_deleted is False

	async def test_restore_unknown_is_404(self, session):
		with pytest.raises(HTTPException) as exc:
			await SoftItemService(session).restore(uuid4())
		assert _status(exc) == 404

	async def test_restore_twice_second_is_404(self, session):
		service = SoftItemService(session)
		item = await _deleted(service, name="a")
		await service.restore(item.uuid)

		with pytest.raises(HTTPException) as exc:
			await service.restore(item.uuid)
		assert _status(exc) == 404

	async def test_restore_cannot_touch_other_model_uuid(self, session):
		hard = await HardItemService(session).create(HardItemCreate(name="h"))
		with pytest.raises(HTTPException):
			await SoftItemService(session).restore(hard.uuid)

	@pytest.mark.parametrize("method", ["list_deleted", "get_deleted", "restore"])
	async def test_archive_methods_on_hard_service_are_programming_errors(self, session, method):
		service = HardItemService(session)
		args = () if method == "list_deleted" else (uuid4(),)

		with pytest.raises(RuntimeError, match="DeleteMode.SOFT"):
			await getattr(service, method)(*args)


class TestArchiveHappy:
	async def test_list_deleted_only_deleted_with_total(self, session):
		service = SoftItemService(session)
		await _create(service, name="live")
		await _deleted(service, name="d1")
		await _deleted(service, name="d2")

		page = await service.list_deleted()
		assert {i.name for i in page.items} == {"d1", "d2"}
		assert page.total_items == 2

	async def test_list_deleted_applies_filters(self, session):
		service = SoftItemService(session)
		await _deleted(service, name="d1")
		await _deleted(service, name="d2")

		page = await service.list_deleted(filters=[SoftItem.name == "d2"])
		assert [i.name for i in page.items] == ["d2"]

	async def test_list_deleted_beyond_last_page_total(self, session):
		service = SoftItemService(session)
		await _create(service, name="live")
		await _deleted(service, name="d1")
		await _deleted(service, name="d2")

		page = await service.list_deleted(page=10, limit=1)
		assert page.items == []
		assert page.total_items == 2

	async def test_restore_brings_record_back(self, session, session_factory):
		service = SoftItemService(session)
		item = await _deleted(service, name="a")

		restored = await service.restore(item.uuid)

		assert restored.uuid == item.uuid
		row = await _row(session_factory, SoftItem, item.uuid)
		assert (row.is_deleted, row.deleted_at) == (False, None)
		assert (await service.get(item.uuid)).name == "a"
		assert [i.name for i in (await service.list()).items] == ["a"]


# ── 409: конфликт уникальности с записью в архиве ───────────────────────────


class TestArchivedConflictAttacks:
	async def test_create_with_archived_name_points_to_archived(self, session):
		service = SoftItemService(session)
		dead = await _deleted(service, name="taken")

		with pytest.raises(HTTPException) as exc:
			await _create(service, name="taken")
		assert _status(exc) == 409
		assert exc.value.detail == {
			"message": ARCHIVED_CONFLICT_DETAIL,
			"archivedUuid": str(dead.uuid),
		}

	async def test_create_with_live_name_is_generic_409(self, session):
		service = SoftItemService(session)
		await _create(service, name="taken")

		with pytest.raises(HTTPException) as exc:
			await _create(service, name="taken")
		assert (_status(exc), exc.value.detail) == (409, UNIQUE_CONFLICT_DETAIL)

	async def test_null_unique_values_do_not_match_archived_nulls(self, session):
		# col == None в SQLAlchemy — это IS NULL. Архивная запись с code=NULL
		# не должна "найтись" как причина конфликта по живому name.
		service = SoftItemService(session)
		await _deleted(service, name="dead", code=None)
		await _create(service, name="live", code=None)

		with pytest.raises(HTTPException) as exc:
			await _create(service, name="live", code=None)
		assert exc.value.detail == UNIQUE_CONFLICT_DETAIL

	async def test_composite_unique_matching_archived(self, session):
		service = SoftItemService(session)
		dead = await _deleted(service, name="dead", grp="g", slot=1)

		with pytest.raises(HTTPException) as exc:
			await _create(service, name="new", grp="g", slot=1)
		assert exc.value.detail["archivedUuid"] == str(dead.uuid)

	async def test_partial_composite_match_is_not_a_conflict(self, session):
		service = SoftItemService(session)
		await _deleted(service, name="dead", grp="g", slot=1)

		created = await _create(service, name="new", grp="g", slot=2)
		assert created.slot == 2

	async def test_explicit_unique_index_matching_archived(self, session):
		# Уникальность только через Index(unique=True) в __table_args__.
		service = SoftItemService(session)
		dead = await _deleted(service, name="dead", ref="R-1")

		with pytest.raises(HTTPException) as exc:
			await _create(service, name="new", ref="R-1")
		assert exc.value.detail["archivedUuid"] == str(dead.uuid)

	async def test_attribute_with_other_column_name_matching_archived(self, session):
		service = SoftItemService(session)
		dead = await _deleted(service, name="dead", label="L")

		with pytest.raises(HTTPException) as exc:
			await _create(service, name="new", label="L")
		assert exc.value.detail["archivedUuid"] == str(dead.uuid)

	async def test_session_is_usable_after_conflict(self, session):
		service = SoftItemService(session)
		await _deleted(service, name="taken")
		with pytest.raises(HTTPException):
			await _create(service, name="taken")

		assert (await _create(service, name="free")).name == "free"

	async def test_update_to_archived_name_points_to_archived(self, session, session_factory):
		service = SoftItemService(session)
		dead_uuid = (await _deleted(service, name="taken")).uuid
		# uuid — заранее: после rollback объекты сессии протухают.
		item_uuid = (await _create(service, name="mine")).uuid

		with pytest.raises(HTTPException) as exc:
			await service.update(item_uuid, ItemUpdate(name="taken"))
		assert exc.value.detail["archivedUuid"] == str(dead_uuid)
		assert (await _row(session_factory, SoftItem, item_uuid)).name == "mine"

	async def test_update_to_live_name_is_409_not_500(self, session):
		service = SoftItemService(session)
		await _create(service, name="taken")
		item = await _create(service, name="mine")

		with pytest.raises(HTTPException) as exc:
			await service.update(item.uuid, ItemUpdate(name="taken"))
		assert (_status(exc), exc.value.detail) == (409, UNIQUE_CONFLICT_DETAIL)

	async def test_update_merges_current_values_into_composite(self, session):
		# В запросе только slot, grp берётся из текущей записи.
		service = SoftItemService(session)
		dead = await _deleted(service, name="dead", grp="g", slot=1)
		item = await _create(service, name="mine", grp="g", slot=2)

		with pytest.raises(HTTPException) as exc:
			await service.update(item.uuid, ItemUpdate(slot=1))
		assert exc.value.detail["archivedUuid"] == str(dead.uuid)

	async def test_hard_service_conflict_is_generic_409(self, session):
		service = HardItemService(session)
		await service.create(HardItemCreate(name="taken"))

		with pytest.raises(HTTPException) as exc:
			await service.create(HardItemCreate(name="taken"))
		assert (_status(exc), exc.value.detail) == (409, UNIQUE_CONFLICT_DETAIL)


class TestArchivedConflictHappy:
	async def test_update_without_changes_is_not_a_conflict(self, session):
		service = SoftItemService(session)
		item = await _create(service, name="mine")
		assert (await service.update(item.uuid, ItemUpdate(name="mine"))).name == "mine"

	async def test_restored_name_frees_nothing_until_deleted_again(self, session):
		service = SoftItemService(session)
		dead = await _deleted(service, name="n")
		await service.restore(dead.uuid)

		with pytest.raises(HTTPException) as exc:
			await _create(service, name="n")
		assert exc.value.detail == UNIQUE_CONFLICT_DETAIL


# ── Хуки ────────────────────────────────────────────────────────────────────


class _HookError(Exception):
	pass


class HookedService(SoftItemService):
	def __init__(
		self, session, session_factory=None, fail_before=False, fail_after=False, fail_update=False
	):
		super().__init__(session)
		self.session_factory = session_factory
		self.fail_before = fail_before
		self.fail_after = fail_after
		self.fail_update = fail_update
		self.seen_before: list[tuple] = []
		self.seen_after: list[tuple] = []
		self.seen_update: list[tuple] = []

	async def before_update(self, instance, changes):
		self.seen_update.append((instance.name, instance.note, dict(changes)))
		if self.fail_update:
			raise _HookError("forbidden")

	async def before_soft_delete(self, instance):
		self.seen_before.append((instance.uuid, instance.is_deleted, instance.deleted_at))
		if self.fail_before:
			raise _HookError("gate down")

	async def after_restore(self, instance):
		committed = await _row(self.session_factory, SoftItem, instance.uuid)
		self.seen_after.append((instance.uuid, committed.is_deleted))
		if self.fail_after:
			raise _HookError("gate down")


class TestHooksAttacks:
	async def test_failing_before_update_changes_nothing(self, session, session_factory):
		service = HookedService(session, fail_update=True)
		item_uuid = (await _create(service, name="a", note="old")).uuid

		with pytest.raises(_HookError):
			await service.update(item_uuid, ItemUpdate(name="b", note="new"))

		row = await _row(session_factory, SoftItem, item_uuid)
		assert (row.name, row.note) == ("a", "old")

	async def test_before_update_not_called_for_deleted_record(self, session):
		service = HookedService(session)
		item_uuid = (await _deleted(service, name="a")).uuid

		with pytest.raises(HTTPException):
			await service.update(item_uuid, ItemUpdate(note="x"))
		assert service.seen_update == []

	async def test_failing_before_soft_delete_keeps_record_live(self, session, session_factory):
		service = HookedService(session, fail_before=True)
		item_uuid = (await _create(service, name="a")).uuid

		with pytest.raises(_HookError):
			await service.delete(item_uuid)

		row = await _row(session_factory, SoftItem, item_uuid)
		assert (row.is_deleted, row.deleted_at) == (False, None)

	async def test_failed_delete_leaves_no_dirty_state_in_session(self, session):
		# После отката тот же сервис видит запись живой, а не "удалённой в памяти".
		service = HookedService(session, fail_before=True)
		item_uuid = (await _create(service, name="a")).uuid
		with pytest.raises(_HookError):
			await service.delete(item_uuid)

		assert (await service.get(item_uuid)).is_deleted is False
		assert [i.name for i in (await service.list()).items] == ["a"]

	async def test_hard_delete_does_not_call_before_soft_delete(self, session):
		class HookedHard(HardItemService):
			called = False

			async def before_soft_delete(self, instance):
				type(self).called = True

		service = HookedHard(session)
		item = await service.create(HardItemCreate(name="h"))
		await service.delete(item.uuid)
		assert HookedHard.called is False

	async def test_after_restore_not_called_when_restore_fails(self, session, session_factory):
		service = HookedService(session, session_factory)
		item = await _create(service, name="live")

		with pytest.raises(HTTPException):
			await service.restore(item.uuid)
		assert service.seen_after == []

	async def test_failing_after_restore_keeps_record_restored(self, session, session_factory):
		# Хук после коммита: его ошибка видна вызывающему, но восстановление уже в БД.
		service = HookedService(session, session_factory, fail_after=True)
		item = await _deleted(service, name="a")

		with pytest.raises(_HookError):
			await service.restore(item.uuid)
		assert (await _row(session_factory, SoftItem, item.uuid)).is_deleted is False


class TestHooksHappy:
	async def test_before_update_sees_old_values_and_only_sent_fields(self, session):
		service = HookedService(session)
		item = await _create(service, name="a", note="old")
		await service.update(item.uuid, ItemUpdate(note="new"))

		assert service.seen_update == [("a", "old", {"note": "new"})]

	async def test_before_soft_delete_sees_marked_record_before_commit(self, session, session_factory):
		service = HookedService(session)
		item = await _create(service, name="a")
		await service.delete(item.uuid)

		((uuid, is_deleted, deleted_at),) = service.seen_before
		assert (uuid, is_deleted) == (item.uuid, True)
		assert deleted_at is not None

	async def test_after_restore_runs_after_commit(self, session, session_factory):
		service = HookedService(session, session_factory)
		item = await _deleted(service, name="a")
		await service.restore(item.uuid)

		# Хук видел запись восстановленной уже в ДРУГОЙ сессии — значит, после коммита.
		assert service.seen_after == [(item.uuid, False)]

	async def test_default_hooks_do_nothing(self, session):
		service = SoftItemService(session)
		item = await _deleted(service, name="a")
		assert (await service.restore(item.uuid)).is_deleted is False
