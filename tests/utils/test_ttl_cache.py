"""utils/ttl_cache.py — TTLCache."""

import pytest

from bc_fastapi.utils.ttl_cache import TTLCache


class FakeClock:
	def __init__(self, now: float = 1000.0):
		self.now = now

	def __call__(self) -> float:
		return self.now


@pytest.fixture
def clock(monkeypatch) -> FakeClock:
	# Только имя в модуле кэша — не time.monotonic глобально.
	fake = FakeClock()
	monkeypatch.setattr("bc_fastapi.utils.ttl_cache.monotonic", fake)
	return fake


class TestTTLCacheAttacks:
	def test_expired_value_is_not_returned(self, clock):
		cache = TTLCache[str, int](ttl=3)
		cache.set("a", 1)

		clock.now += 3
		assert cache.get("a") is None
		assert len(cache) == 0

	def test_expired_value_is_not_popped(self, clock):
		cache = TTLCache[str, int](ttl=3)
		cache.set("a", 1)

		clock.now += 3
		assert cache.pop("a") is None

	def test_pop_is_one_time(self, clock):
		cache = TTLCache[str, int](ttl=3)
		cache.set("a", 1)

		assert cache.pop("a") == 1
		assert cache.pop("a") is None
		assert cache.get("a") is None

	def test_flood_of_new_keys_is_bounded(self, clock):
		cache = TTLCache[int, int](ttl=60, max_size=100)
		for i in range(10_000):
			cache.set(i, i)

		assert len(cache) == 100
		# Выжили самые свежие.
		assert cache.get(9_999) == 9_999
		assert cache.get(0) is None

	def test_overflow_drops_expired_before_fresh(self, clock):
		cache = TTLCache[str, int](ttl=3, max_size=3)
		cache.set("old1", 1)
		cache.set("old2", 2)
		clock.now += 2
		cache.set("fresh", 3)
		clock.now += 1.5  # old1, old2 протухли, fresh — нет

		cache.set("new", 4)

		assert cache.get("fresh") == 3
		assert cache.get("new") == 4
		assert len(cache) == 2

	def test_overwrite_refreshes_expiry_and_order(self, clock):
		# Перезаписанный ключ не должен вылететь первым как "самый старый".
		cache = TTLCache[str, int](ttl=10, max_size=2)
		cache.set("a", 1)
		cache.set("b", 2)
		cache.set("a", 11)

		cache.set("c", 3)

		assert cache.get("a") == 11
		assert cache.get("b") is None
		assert cache.get("c") == 3

	def test_overwrite_does_not_evict_other_keys(self, clock):
		cache = TTLCache[str, int](ttl=10, max_size=2)
		cache.set("a", 1)
		cache.set("b", 2)

		cache.set("b", 22)

		assert cache.get("a") == 1
		assert cache.get("b") == 22

	def test_zero_ttl_disables_cache(self, clock):
		cache = TTLCache[str, int](ttl=0)
		cache.set("a", 1)

		# len до get: get сам вычищает протухшее и скрыл бы мёртвые записи.
		assert len(cache) == 0
		assert cache.get("a") is None

	def test_non_positive_max_size_is_rejected(self):
		with pytest.raises(ValueError):
			TTLCache[str, int](ttl=3, max_size=0)


class TestTTLCacheHappy:
	def test_value_lives_until_ttl(self, clock):
		cache = TTLCache[str, int](ttl=3)
		cache.set("a", 1)

		clock.now += 2.9
		assert cache.get("a") == 1

	def test_missing_key_is_none(self, clock):
		assert TTLCache[str, int](ttl=3).get("nope") is None

	def test_clear(self, clock):
		cache = TTLCache[str, int](ttl=3)
		cache.set("a", 1)
		cache.clear()

		assert cache.get("a") is None
