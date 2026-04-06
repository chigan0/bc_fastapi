from enum import StrEnum
from typing import Optional, Type

from sqlalchemy import String
from sqlalchemy.types import TypeDecorator


class EnumType(TypeDecorator):
    """
    Кастомный тип для хранения StrEnum как VARCHAR в базе.

    В базе — строка, в Python — enum объект.
    Невалидное значение вызывает ValueError до записи в БД.

    Использование:
        class TicketStatus(StrEnum):
            CREATED = "created"
            IN_PROGRESS = "in_progress"

        status: Mapped[TicketStatus] = mapped_column(
            EnumType(TicketStatus), default=TicketStatus.CREATED
        )
    """

    impl = String
    cache_ok = True

    def __init__(self, enum_class: Type[StrEnum], length: int = 50):
        self.enum_class = enum_class
        self._valid_values = {e.value for e in enum_class}
        super().__init__(length)

    def process_bind_param(self, value, dialect) -> Optional[str]:
        if value is None:
            return None

        if isinstance(value, self.enum_class):
            return value.value

        if value in self._valid_values:
            return value

        raise ValueError(
            f"Invalid value '{value}' for {self.enum_class.__name__}. "
            f"Allowed: {', '.join(sorted(self._valid_values))}"
        )

    def process_result_value(self, value, dialect) -> Optional[StrEnum]:
        if value is None:
            return None

        return self.enum_class(value)
