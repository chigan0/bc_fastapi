from enum import StrEnum


class LabeledEnum(StrEnum):
    """
    StrEnum with an optional human-readable label per member.

    Example:
        class TicketStatus(LabeledEnum):
            CREATED    = "created",    "Создана"
            IN_PROGRESS = "in_progress", "В работе"

        TicketStatus.CREATED.value  # "created"
        TicketStatus.CREATED.label  # "Создана"
        str(TicketStatus.CREATED)   # "created"
    """

    def __new__(cls, value, label: str | None = None):
        obj = str.__new__(cls, value)
        obj._value_ = value
        obj._label_ = label or value
        return obj

    @property
    def label(self) -> str:
        return self._label_
