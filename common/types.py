import re
from datetime import date
from typing import Annotated

from email_validator import validate_email, EmailNotValidError
from pydantic import BeforeValidator, GetCoreSchemaHandler
from pydantic_core import core_schema

from bc_fastapi.core.context import get_request_base_url
from bc_fastapi.core.settings import get_settings


class _MediaUrlMarker:
	@classmethod
	def __get_pydantic_core_schema__(cls, source_type, handler: GetCoreSchemaHandler):
		return core_schema.no_info_plain_validator_function(
			cls._validate,
			serialization=core_schema.plain_serializer_function_ser_schema(
				cls._serialize,
				info_arg=False,
			),
		)

	@classmethod
	def __get_pydantic_json_schema__(cls, _core_schema, handler):
		return {"type": "string", "format": "uri"}

	@staticmethod
	def _validate(value):
		return value

	@staticmethod
	def _serialize(value: str | None) -> str | None:
		if not value or value.startswith(("http://", "https://")):
			return value
		base = get_request_base_url()

		if not base:
			return value

		# value — путь относительно FileStorage.base_dir (например
		# "contracts/uuid/scan/x.pdf"), сам по себе не резолвится в URL —
		# StaticFiles смонтирован на settings.media_url (см. bc_fastapi/main.py),
		# поэтому префикс и разделитель нужно добавлять явно, а не просто
		# склеивать base+value (иначе получится "http://hostcontracts/..." —
		# без /media и без "/").
		media_url = get_settings().media_url.rstrip("/")
		return f"{base}{media_url}/{value.lstrip('/')}"


MediaUrl = Annotated[str | None, _MediaUrlMarker]


class _LowerEmailMarker:
	@classmethod
	def __get_pydantic_core_schema__(cls, source_type, handler: GetCoreSchemaHandler):
		return core_schema.chain_schema([
			core_schema.str_schema(),
			core_schema.no_info_plain_validator_function(cls._validate),
		])

	@classmethod
	def __get_pydantic_json_schema__(cls, _core_schema, handler):
		return {"type": "string", "format": "email"}

	@classmethod
	def _validate(cls, v: object) -> str:
		try:
			result = validate_email(v, check_deliverability=False)
			return result.normalized.lower()
		except EmailNotValidError as e:
			raise ValueError(str(e))


LowerEmail = Annotated[str, _LowerEmailMarker]


class _PhoneE164Marker:
	_pattern = re.compile(r"^\+\d{7,15}$")
	_error_msg = "Номер телефона должен быть в формате E.164: +<7–15 цифр> (например, +77001234567)"

	@classmethod
	def __get_pydantic_core_schema__(cls, source_type, handler: GetCoreSchemaHandler):
		return core_schema.chain_schema([
			core_schema.str_schema(),
			core_schema.no_info_plain_validator_function(cls._validate),
		])

	@classmethod
	def __get_pydantic_json_schema__(cls, _core_schema, handler):
		return {"type": "string", "format": "phone", "pattern": cls._pattern.pattern, "example": "+77001234567"}

	@classmethod
	def _validate(cls, v: object) -> str:
		if not isinstance(v, str) or not cls._pattern.fullmatch(v):
			raise ValueError(cls._error_msg)
		return v


class _PhoneKZMarker(_PhoneE164Marker):
	_pattern = re.compile(r"^\+7\d{10}$")
	_error_msg = "Казахстанский номер должен быть в формате +7XXXXXXXXXX (12 символов)"

	@classmethod
	def __get_pydantic_json_schema__(cls, _core_schema, handler):
		return {"type": "string", "format": "phone", "pattern": cls._pattern.pattern, "example": "+77001234567"}


PhoneE164 = Annotated[str, _PhoneE164Marker]
PhoneKZ = Annotated[str, _PhoneKZMarker]


def _parse_date(v: object) -> date:
	if isinstance(v, date):
		return v
	if isinstance(v, str):
		return date.fromisoformat(v)
	raise ValueError(f"Неверный формат даты: {v!r}")


ISODate = Annotated[date, BeforeValidator(_parse_date)]
