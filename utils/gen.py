import random
import string
from enum import StrEnum


class GenMode(StrEnum):
	DIGITS = "digits"
	LETTERS = "letters"
	MIX = "mix"


_CHARSETS = {
	GenMode.DIGITS:  string.digits,
	GenMode.LETTERS: string.ascii_uppercase,
	GenMode.MIX:     string.ascii_uppercase + string.digits,
}


def generate_number(prefix: str, length: int = 6, mode: GenMode = GenMode.DIGITS) -> str:
	"""
	Generate a reference number.

	>>> generate_number("BC", length=6, mode=GenMode.DIGITS)
	'BC-482901'
	>>> generate_number("TK", length=4, mode=GenMode.LETTERS)
	'TK-AXBF'
	>>> generate_number("OR", length=8, mode=GenMode.MIX)
	'OR-A3BF82KQ'
	"""
	charset = _CHARSETS[mode]
	body = "".join(random.choices(charset, k=length))
	return f"{prefix.upper()}-{body}"

print(generate_number("BC-CONST"))