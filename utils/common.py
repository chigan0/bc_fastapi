import inspect
import json
import posixpath
from enum import Enum
from urllib.parse import urljoin
from datetime import datetime, UTC
from typing import Optional, Callable, Any, overload
from zoneinfo import ZoneInfo

import aiofiles
from anyio import Path

from bc_fastapi.core.debug import debug_print


async def create_dir_if_not_exists(path: str):
	await Path(path).mkdir(parents=True, exist_ok=True)


def to_camel(string: str) -> str:
	parts = string.split('_')
	return parts[0] + ''.join(word.capitalize() for word in parts[1:])


def parse_datetime_safely(date_str: str, time_str: str) -> Optional[datetime]:
	if not date_str or not time_str:
		return None
	try:
		return datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M:%S")
	except ValueError:
		return None


def open_file(path: str, is_json: bool = False):
	with open(path, "r", encoding="utf-8") as file:
		content = file.read()
	return json.loads(content) if is_json else content


async def open_file_async(path: str, is_json: bool = False):
	async with aiofiles.open(path, "r", encoding="utf-8") as file:
		content = await file.read()

	return json.loads(content) if is_json else content


def open_json_file(path: str):
	with open(path, "r", encoding="utf-8") as file:
		return json.load(file)


def write_to_file(path: str, content: str):
	with open(path, "a", encoding="utf-8") as file:
		file.write(content)


async def write_to_file_async(path: str, content: str):
	async with aiofiles.open(path, "a", encoding="utf-8") as file:
		await file.write(content)


def save_file(path: str, content: str):
	with open(path, "w", encoding="utf-8") as file:
		file.write(content)


def utcnow(tz: ZoneInfo | None = None, strip_tz: bool = True) -> datetime:
	dt = datetime.now(UTC)
	if tz is not None:
		dt = dt.astimezone(tz)
	return dt.replace(tzinfo=None) if strip_tz else dt


def time2str(datetime: datetime):
	return datetime.strftime("%H:%M:%S")


def date2str(datetime: datetime):
	return datetime.strftime("%Y-%m-%d")


async def call_sync_or_async(fn: Callable, *args) -> Any:
	"""Вызывает sync или async callable прозрачно."""
	result = fn(*args)
	if inspect.isawaitable(result):
		return await result
	return result


def add_sender_prefix(message: str, sender: str):
	days_short = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
	now = utcnow()
	week_day = days_short[now.weekday()]
	date_str = now.strftime("%Y-%m-%d %H:%M:%S")

	debug_print(f"{date_str} {week_day}", label="sender_prefix")
	return f"[{date_str}, {week_day}] {sender}: " + message


@overload
def build_url(base: str, *parts: str) -> str: ...
@overload
def build_url(base: str, *parts: Enum) -> str: ...

def build_url(base: str, *parts: str | Enum) -> str:
	if isinstance(parts[0], Enum):
		path = posixpath.join(*[p.value for p in parts])  # type: ignore[union-attr]
	else:
		path = posixpath.join(*parts)  # type: ignore[arg-type]
	return urljoin(base, path)

