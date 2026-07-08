from enum import Enum

from ..common.enums import LabeledEnum

class ChangeRequestType(LabeledEnum):
	CREATE = "CREATE", "Создание"
	UPDATE = "UPDATE", "Изменение"
	PATCH  = "PATCH", "Частичное изменение"
	DELETE = "DELETE", "Удаление (Мягкое)"


class ChangeRequestStatus(LabeledEnum):
	PENDING = "PENDING", "На рассмотрении"
	APPROVED = "APPROVED", "Одобрено"
	REJECTED = "REJECTED", "Отклонено"
	CANCELLED = "CANCELLED", "Отозвана"


class ReviewVote(LabeledEnum):
	APPROVED = "APPROVED", "Согласовано"
	REJECTED = "REJECTED", "Отклонено"


class RegistryMode(Enum):
	REDIS_REQUIRED = "redis_required"
	FALLBACK = "fallback"


class Currency(LabeledEnum):
	KZT = "KZT", "Казахстанский тенге"
	USD = "USD", "Доллар США"
	EUR = "EUR", "Евро"
	RUB = "RUB", "Российский рубль"