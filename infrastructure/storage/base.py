from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass
class UploadedFile:
	"""Результат сохранения файла — то что кладём в БД."""
	original_name: str   # "отчёт Q1.pdf"
	storage_path: str    # "tickets/2026/03/uuid.pdf"  или S3 key
	mime_type: str       # "application/pdf"
	size_bytes: int
	content_hash: str    # sha256 содержимого файла


class FileStorage(ABC):

	@abstractmethod
	async def save(
		self,
		data: bytes,
		original_name: str,
		mime_type: str,
		folder: str = "",
	) -> UploadedFile:
		"""Сохранить файл, вернуть метаданные."""
		...

	@abstractmethod
	async def delete(self, storage_path: str) -> None:
		"""Удалить файл по storage_path."""
		...

	@abstractmethod
	async def read(self, storage_path: str) -> bytes:
		"""Прочитать файл по storage_path.
		TODO: заменить на async-генератор чанков для StreamingResponse
			  чтобы не грузить большие файлы целиком в память.
		"""
		...

	@abstractmethod
	def public_url(self, storage_path: str) -> str:
		"""Вернуть URL для скачивания (локально — /media/..., S3 — presigned URL)."""
		...

	@abstractmethod
	def reserve_path(self, original_name: str, folder: str = "") -> Path:
		"""
		Зарезервировать реальный локальный путь для потоковой записи большого файла
		САМИМ вызывающим кодом — мимо save(data: bytes), чтобы не собирать
		весь файл в памяти процесса перед записью (актуально для генераторов
		больших файлов, например склейки PDF). Гарантирует существование
		родительской директории, но сам файл не создаёт и не трогает.
		После записи — обязательно вызвать finalize().
		"""
		...

	@abstractmethod
	async def finalize(self, path: Path, original_name: str, mime_type: str) -> UploadedFile:
		"""
		Досчитать метаданные (hash/size) для файла, который вызывающий код уже
		записал по пути из reserve_path(), потоково (без загрузки файла целиком
		в память за раз), и вернуть UploadedFile — как после save().
		"""
		...
