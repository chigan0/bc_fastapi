from ..common.enums import LabeledEnum

class ChangeRequestType(LabeledEnum):
	CREATE = "CREATE", "Создание"
	UPDATE = "UPDATE", "Изменение"
	DELETE = "DELETE", "Удаление (Мягкое)"


class ChangeRequestStatus(LabeledEnum):
	PENDING = "PENDING", "На рассмотрении"
	APPROVED = "APPROVED", "Одобрено"
	REJECTED = "REJECTED", "Отклонено"
	CANCELLED = "CANCELLED", "Отозвана"


class ReviewVote(LabeledEnum):
	APPROVED = "APPROVED", "Согласовано"
	REJECTED = "REJECTED", "Отклонено"