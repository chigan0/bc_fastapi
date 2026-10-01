"""common/crud/utils.py — сборка WHERE-условий для фильтров через связи ('__')."""

import pytest
from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from bc_fastapi.common.crud.enums import LOOKUP_OPS, Lookup
from bc_fastapi.common.crud.utils import resolve_filter_field


class _Base(DeclarativeBase):
	pass


class _Owner(_Base):
	"""Корень: owner --< membership >-- group (как user --< user_tenants >-- tenant)."""
	__tablename__ = "crud_utils_owner"
	id: Mapped[int] = mapped_column(primary_key=True)
	memberships: Mapped[list["_Membership"]] = relationship(back_populates="owner")


class _Membership(_Base):
	__tablename__ = "crud_utils_membership"
	owner_id: Mapped[int] = mapped_column(ForeignKey("crud_utils_owner.id"), primary_key=True)
	group_id: Mapped[int] = mapped_column(ForeignKey("crud_utils_group.id"), primary_key=True)
	owner: Mapped[_Owner] = relationship(back_populates="memberships")
	group: Mapped["_Group"] = relationship()


class _Group(_Base):
	__tablename__ = "crud_utils_group"
	id: Mapped[int] = mapped_column(primary_key=True)
	code: Mapped[str] = mapped_column(String(32))


def _sql(clause) -> str:
	return str(clause.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))


class TestRelationshipTraversalAttacks:
	def test_two_hops_are_nested_from_the_root(self):
		# Раньше условия вкладывались в обратном порядке:
		# Membership.group.has(Owner.memberships.any(...)) — условие не про
		# фильтруемого Owner, истинно почти для всех строк (фильтр по тенанту
		# в списке юзеров misha-id не фильтровал ничего).
		_, build = resolve_filter_field(_Owner, "memberships__group__code")
		clause = build("x", LOOKUP_OPS[Lookup.exact])

		expected = _Owner.memberships.any(_Membership.group.has(_Group.code == "x"))
		assert _sql(clause) == _sql(expected)

	def test_outermost_condition_is_on_root_table(self):
		_, build = resolve_filter_field(_Owner, "memberships__group__code")
		sql = _sql(build("x", LOOKUP_OPS[Lookup.exact]))

		# Внешний EXISTS коррелирован с корневой таблицей owner.
		assert sql.startswith("EXISTS (SELECT 1 \nFROM crud_utils_membership")
		assert "crud_utils_owner.id = crud_utils_membership.owner_id" in sql


class TestRelationshipTraversalHappy:
	def test_single_hop_scalar_uses_has(self):
		_, build = resolve_filter_field(_Membership, "group__code")
		clause = build("x", LOOKUP_OPS[Lookup.exact])
		assert _sql(clause) == _sql(_Membership.group.has(_Group.code == "x"))

	def test_single_hop_collection_uses_any(self):
		_, build = resolve_filter_field(_Owner, "memberships__group_id")
		clause = build(1, LOOKUP_OPS[Lookup.exact])
		assert _sql(clause) == _sql(_Owner.memberships.any(_Membership.group_id == 1))

	def test_plain_field_has_no_builder(self):
		py_type, build = resolve_filter_field(_Group, "code")
		assert build is None
		assert py_type is str

	@pytest.mark.parametrize("lookup", [Lookup.icontains, Lookup.gte])
	def test_lookup_applied_to_target_column(self, lookup):
		_, build = resolve_filter_field(_Owner, "memberships__group__code")
		clause = build("x", LOOKUP_OPS[lookup])
		expected = _Owner.memberships.any(
			_Membership.group.has(LOOKUP_OPS[lookup](_Group.code, "x"))
		)
		assert _sql(clause) == _sql(expected)
