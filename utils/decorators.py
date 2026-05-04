import time
from functools import wraps
from typing import Callable, Any

from bc_fastapi.core.debug import debug_print


def lock(func):
	@wraps(func)
	async def wrapper(cls, *args, **kwargs):
		client_id = args[0]
		async with cls.locs[client_id]:
			return await func(cls, *args, **kwargs)

	return wrapper


def timeit(func: Callable[..., Any]):
	"""Декоратор для измерения времени выполнения функции."""
	@wraps(func)
	async def async_wrapper(*args, **kwargs):
		start = time.perf_counter()
		result = await func(*args, **kwargs)
		elapsed = time.perf_counter() - start
		debug_print(f"[{func.__name__}] {elapsed:.3f}s", label="timeit")
		return result

	@wraps(func)
	def sync_wrapper(*args, **kwargs):
		start = time.perf_counter()
		result = func(*args, **kwargs)
		elapsed = time.perf_counter() - start
		debug_print(f"[{func.__name__}] {elapsed:.3f}s", label="timeit")
		return result

	import asyncio
	if asyncio.iscoroutinefunction(func):
		return async_wrapper
	return sync_wrapper
