import time
from functools import wraps
from typing import Callable, Any

from langfuse import get_client
from bc_fastapi.api.di import product_name
from bc_fastapi.core.debug import debug_print


def lock(func):
	@wraps(func)
	async def wrapper(cls, *args, **kwargs):
		client_id = args[0]
		async with cls.locs[client_id]:
			return await func(cls, *args, **kwargs)

	return wrapper


def client_trace(trace_name: str, use_inst: bool = False):
	def decorator(func: Callable[..., Any]):
		@wraps(func)
		async def async_wrapper(*args, **kwargs):
			langfuse = get_client()

			with langfuse.start_as_current_span(name=trace_name) as trace:
				__kwargs = {
					"tags": [ product_name ],
				}
       
				if use_inst:
					instance = args[0]  # self
        
					__kwargs = {
						**__kwargs,
						"user_id": instance.client_id,
						"session_id": instance.session_id,
					}
				
				trace.update_trace(**__kwargs)
				return await func(*args, trace=trace, **kwargs)

		return async_wrapper

	return decorator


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
