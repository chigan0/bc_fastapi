from time import monotonic
from typing import Generic, Hashable, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class TTLCache(Generic[K, V]):
	"""Кэш в памяти процесса: запись живёт ttl секунд, записей не больше max_size.

	При переполнении сначала выкидываются протухшие, затем самые старые — поток
	новых ключей не раздует память. Часы — monotonic: перевод системного
	времени не продлевает и не обрывает записи. ttl <= 0 — кэш выключен
	(set ничего не сохраняет)."""

	def __init__(self, ttl: float, max_size: int = 10_000):
		if max_size <= 0:
			raise ValueError("max_size must be positive")
		self._ttl = ttl
		self._max_size = max_size
		# Порядок dict = порядок вставки = порядок протухания (ttl общий).
		self._items: dict[K, tuple[float, V]] = {}

	def get(self, key: K) -> V | None:
		item = self._items.get(key)
		if item is None:
			return None
		expires_at, value = item
		if monotonic() >= expires_at:
			del self._items[key]
			return None
		return value

	def set(self, key: K, value: V) -> None:
		if self._ttl <= 0:
			return
		# Перезапись переносит ключ в конец — иначе сломается порядок протухания.
		self._items.pop(key, None)
		if len(self._items) >= self._max_size:
			self._evict()
		self._items[key] = (monotonic() + self._ttl, value)

	def pop(self, key: K) -> V | None:
		"""Взять и удалить (одноразовые коды и т.п.). Протухшее — None."""
		item = self._items.pop(key, None)
		if item is None:
			return None
		expires_at, value = item
		return value if monotonic() < expires_at else None

	def clear(self) -> None:
		self._items.clear()

	def __len__(self) -> int:
		return len(self._items)

	def _evict(self) -> None:
		now = monotonic()
		while self._items:
			oldest = next(iter(self._items))
			expires_at, _ = self._items[oldest]
			if expires_at > now and len(self._items) < self._max_size:
				break
			del self._items[oldest]
