import json
import time
from pathlib import Path

import aiofiles
import aiofiles.os

from bc_fastapi.core.settings import get_settings


class FileTokenCache:
	def __init__(self, path: Path | str | None = None):
		self._path = Path(path) if path else get_settings().cache_dir / "token_cache.json"
		self._path.parent.mkdir(parents=True, exist_ok=True)

	async def _load(self) -> dict:
		if not await aiofiles.os.path.exists(self._path):
			return {}
		try:
			async with aiofiles.open(self._path, "r") as f:
				return json.loads(await f.read())
		except Exception:
			return {}

	async def _save(self, data: dict) -> None:
		now = time.time()
		data = {k: v for k, v in data.items() if v["expires_at"] > now}
		async with aiofiles.open(self._path, "w") as f:
			await f.write(json.dumps(data))

	async def get(self, key: str) -> str | None:
		data = await self._load()
		entry = data.get(key)
		if not entry:
			return None
		if time.time() > entry["expires_at"]:
			return None
		return entry["token"]

	async def set(self, key: str, value: str, ttl: int) -> None:
		data = await self._load()
		data[key] = {"token": value, "expires_at": time.time() + ttl}
		await self._save(data)
