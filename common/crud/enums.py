from enum import Enum


class DeleteMode(str, Enum):
	SOFT = "soft"  # is_deleted=True (модель обязана наследовать SoftDeleteMixin)
	HARD = "hard"  # физическое удаление строки


class ListSource(str, Enum):
	ACTIVE  = "active"   # обычный список — без удалённых
	ARCHIVE = "archive"  # архив — только удалённые (soft delete)


class Lookup(str, Enum):
	exact     = "exact"
	gt        = "gt"
	gte       = "gte"
	lt        = "lt"
	lte       = "lte"
	contains  = "contains"
	icontains = "icontains"


LOOKUP_OPS = {
	Lookup.exact:     lambda col, val: col == val,
	Lookup.gt:        lambda col, val: col > val,
	Lookup.gte:       lambda col, val: col >= val,
	Lookup.lt:        lambda col, val: col < val,
	Lookup.lte:       lambda col, val: col <= val,
	Lookup.contains:  lambda col, val: col.like(f"%{val}%"),
	Lookup.icontains: lambda col, val: col.ilike(f"%{val}%"),
}