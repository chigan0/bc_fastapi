import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from bc_fastapi.api.di import product_name
from bc_fastapi.utils.common import open_file_async

from .dto import CacheEntry


class PromptManager:
	COMMON_ROOT = Path("products/Common")
	PRODUCT_ROOT = Path(f"products/{product_name}")

	# {{var}}  или {{ user.name }}
	_braces_pattern = re.compile(r"\{\{\s*([A-Za-z0-9_.]+)\s*\}\}")

	# Кэш: name -> CacheEntry(mtime, content)
	_cache: Dict[str, CacheEntry] = {}

	@classmethod
	def _resolve_path(cls, name: str) -> Path:
		"""Возвращает путь к промпту (product-specific или common)."""
		product_path = cls.PRODUCT_ROOT / f"prompts/{name}"
		if product_path.exists():
			return product_path
		return cls.COMMON_ROOT / f"prompts/{name}"

	@classmethod
	async def get_prompt(cls, name: str) -> str:
		"""
		Грузит промт по имени с кэшированием.
		Кэш инвалидируется при изменении mtime файла.
		"""
		path = cls._resolve_path(name)
		current_mtime = path.stat().st_mtime

		cached = cls._cache.get(name)
		if cached and cached.mtime == current_mtime:
			return cached.content

		content = await open_file_async(path)
		cls._cache[name] = CacheEntry(mtime=current_mtime, content=content)
		return content

	@classmethod
	async def get_json_config(cls, relative_path: str) -> Dict[str, Any]:
		"""
		Удобный helper для чтения JSON-конфигов относительно PRODUCT_ROOT.
		Например: configs/pipeline.json
		"""
		path = cls.PRODUCT_ROOT / relative_path
		return await open_file_async(path, is_json=True)

	# ========= Подстановка переменных {{var}} =========

	@classmethod
	def _resolve_key(cls, data: Mapping[str, Any], key: str) -> Optional[Any]:
		"""
		Поддержка ключей с точками: user.name → data["user"]["name"]
		"""
		current: Any = data
		for part in key.split("."):
			if isinstance(current, Mapping) and part in current:
				current = current[part]
			else:
				return None
		return current

	@classmethod
	def render_template(
		cls,
		template: str,
		variables: Mapping[str, Any],
	) -> str:
		"""
		Заменяет {{var}} в template значениями из variables.
		Поддерживает ключи с точками: {{user.name}}.
		Всё приводится к строке, списки склеиваются через ', '.
		"""

		def replacer(match: re.Match) -> str:
			key = match.group(1)  # то, что внутри {{...}}
			value = cls._resolve_key(variables, key)
			if value is None:
				# если нет значения — оставляем как есть, чтобы было видно проблему
				return match.group(0)

			# приводим к строке
			if isinstance(value, list):
				return ", ".join(map(str, value))
			return str(value)

		return cls._braces_pattern.sub(replacer, template)

	@classmethod
	async def get_and_render(
		cls,
		name: str,
		variables: Mapping[str, Any],
	) -> str:
		"""
		Комбо: грузит промт по имени и сразу подставляет переменные {{...}}.
		"""
		template = await cls.get_prompt(name)
		return cls.render_template(template, variables)

	# ========= Проверка незакрытых переменных =========

	@classmethod
	def find_placeholders(cls, template: str) -> List[str]:
		"""
		Находит все {{var}} в тексте.
		Можно использовать для дебага, если что-то не подставилось.
		"""
		return cls._braces_pattern.findall(template)

	@classmethod
	def clear_cache(cls) -> None:
		"""Очищает весь кэш промптов."""
		cls._cache.clear()
