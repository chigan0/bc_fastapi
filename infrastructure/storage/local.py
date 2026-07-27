import hashlib
import uuid
from pathlib import Path

import aiofiles

from bc_fastapi.core.settings import get_settings
from .base import FileStorage, UploadedFile


class LocalStorage(FileStorage):
	def __init__(self, base_dir: Path, base_url: str = "/media"):
		self.base_dir = base_dir
		self.base_url = base_url.rstrip("/")

	async def save(
		self,
		data: bytes,
		original_name: str,
		mime_type: str,
		folder: str = "",
	) -> UploadedFile:
		ext = Path(original_name).suffix.lower()
		relative_path = Path(folder) / f"{uuid.uuid4().hex}{ext}"
		abs_path = self.base_dir / relative_path

		abs_path.parent.mkdir(parents=True, exist_ok=True)

		async with aiofiles.open(abs_path, "wb") as f:
			await f.write(data)

		return UploadedFile(
			original_name=original_name,
			storage_path=relative_path.as_posix(),
			mime_type=mime_type,
			size_bytes=len(data),
			content_hash=hashlib.blake2b(data).hexdigest(),
		)

	async def delete(self, storage_path: str) -> None:
		abs_path = self.base_dir / storage_path

		if abs_path.exists():
			abs_path.unlink()

	async def read(self, storage_path: str) -> bytes:
		abs_path = self.base_dir / storage_path
		
		async with aiofiles.open(abs_path, "rb") as f:
			return await f.read()

	def public_url(self, storage_path: str) -> str:
		base = get_settings().base_url
		return f"{base}{self.base_url}/{storage_path}"

	def reserve_path(self, original_name: str, folder: str = "") -> Path:
		ext = Path(original_name).suffix.lower()
		relative_path = Path(folder) / f"{uuid.uuid4().hex}{ext}"
		abs_path = self.base_dir / relative_path

		abs_path.parent.mkdir(parents=True, exist_ok=True)

		return abs_path

	async def finalize(self, path: Path, original_name: str, mime_type: str) -> UploadedFile:
		hasher = hashlib.blake2b()
		size = 0

		async with aiofiles.open(path, "rb") as f:
			while chunk := await f.read(1024 * 1024):
				hasher.update(chunk)
				size += len(chunk)

		return UploadedFile(
			original_name=original_name,
			storage_path=path.relative_to(self.base_dir).as_posix(),
			mime_type=mime_type,
			size_bytes=size,
			content_hash=hasher.hexdigest(),
		)
