from enum import Enum

class TokenSource(str, Enum):
	HEADER = "header"
	COOKIE = "cookie"


class TokenType(str, Enum):
	ACCESS = "access"
	REFRESH = "refresh"
	SERVICE = "service"
