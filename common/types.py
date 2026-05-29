from datetime import date
from typing import Annotated

from email_validator import validate_email, EmailNotValidError
from pydantic import BeforeValidator, GetCoreSchemaHandler
from pydantic_core import core_schema

from bc_fastapi.core.context import get_request_base_url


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
		return f"{base}{value}" if base else value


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


def _parse_date(v: object) -> date:
	if isinstance(v, date):
		return v
	if isinstance(v, str):
		return date.fromisoformat(v)
	raise ValueError(f"Неверный формат даты: {v!r}")


ISODate = Annotated[date, BeforeValidator(_parse_date)]
