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


def generate_key(
	prefix: str,
	chunks: int,
	chunk_length: int,
	mode: GenMode = GenMode.MIX,
	chunk_sep: str = "-",
) -> str:
	"""
	Generate a structured key with chunked body.

	>>> generate_key("BC-OKS-CLIENT", chunks=4, chunk_length=4)
	'BC-OKS-CLIENT-YXLY-2KJB-IA2E-X9UA'
	>>> generate_key("APP", chunks=3, chunk_length=6, chunk_sep=".")
	'APP-A3BF82.KQ9XLY.2KJBIA'
	"""
	flat = generate_number(prefix, length=chunks * chunk_length, mode=mode)
	raw = flat.removeprefix(f"{prefix.upper()}-")
	chunked = chunk_sep.join(raw[i:i + chunk_length] for i in range(0, len(raw), chunk_length))
	return f"{prefix.upper()}-{chunked}"

