from enum import Enum


class MailBodyType(str, Enum):
    HTML = "HTML"
    TEXT = "Text"
