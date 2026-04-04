import re
from enum import StrEnum
from typing import Optional

_SIZE_UNITS = {"b": 1, "kb": 1024, "mb": 1024**2, "gb": 1024**3}
_SIZE_PATTERN = re.compile(r"^(\d+(?:\.\d+)?)\s*([a-zA-Z]{1,2})$")


class MaxFileSize:
	"""Типизированный размер файла. Использование: MaxFileSize('2mb'), MaxFileSize('500kb'), MaxFileSize(1024)."""

	def __init__(self, value: int | str):
		if isinstance(value, int):
			self.bytes = value
		elif isinstance(value, str):
			match = _SIZE_PATTERN.match(value.strip().lower())
			if not match:
				raise ValueError(f"Invalid size format: '{value}'. Use e.g. '2mb', '500kb', '1gb'")

			num, unit = float(match.group(1)), match.group(2)
			if unit not in _SIZE_UNITS:
				raise ValueError(f"Unknown unit '{unit}'. Supported: {', '.join(_SIZE_UNITS)}")

			self.bytes = int(num * _SIZE_UNITS[unit])
		else:
			raise TypeError(f"MaxFileSize expects int or str, got {type(value).__name__}")

	def __int__(self) -> int:
		return self.bytes

	def __repr__(self) -> str:
		return f"MaxFileSize({self.bytes} bytes)"


class FileAccept(StrEnum):
	# Изображения
	PNG = "image/png"
	JPEG = "image/jpeg"
	WEBP = "image/webp"
	SVG = "image/svg+xml"
	GIF = "image/gif"
	IMAGE_ALL = "image/*"

	# Документы
	PDF = "application/pdf"
	DOC = "application/msword"
	DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
	XLS = "application/vnd.ms-excel"
	XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
	CSV = "text/csv"
	TXT = "text/plain"

	# Архивы
	ZIP = "application/zip"
	RAR = "application/vnd.rar"

	# Видео
	MP4 = "video/mp4"
	WEBM = "video/webm"
	VIDEO_ALL = "video/*"

	# Аудио
	MP3 = "audio/mpeg"
	WAV = "audio/wav"
	AUDIO_ALL = "audio/*"


class FileValidationError(ValueError):
	pass


class FileValidator:
	def __init__(
		self,
		accept: list[FileAccept],
		max_size: Optional[MaxFileSize] = None,
	):
		self.accept = accept
		self.max_size = max_size

	def _is_type_allowed(self, mime_type: str) -> bool:
		for rule in self.accept:
			if rule.value.endswith("/*"):
				prefix = rule.value.split("/")[0]
				if mime_type.startswith(f"{prefix}/"):
					return True
			elif mime_type == rule.value:
				return True
		return False

	def validate(self, data: bytes, mime_type: str) -> None:
		if not self._is_type_allowed(mime_type):
			allowed = ", ".join(r.value for r in self.accept)
			raise FileValidationError(
				f"File type '{mime_type}' is not allowed. Allowed: {allowed}"
			)

		if self.max_size and len(data) > self.max_size.bytes:
			raise FileValidationError(
				f"File size {len(data)} bytes exceeds limit of {self.max_size.bytes} bytes"
			)
