from inspect import iscoroutinefunction
from typing import Any, Callable

async def run_callback(callback: Callable, *args, **kwargs) -> Any:     
	if iscoroutinefunction(callback):
		return await callback(*args, **kwargs)

	return callback(*args, **kwargs)


async def loop_input(callback: callable, *args, **kwargs) -> Any:
	while True:
		status, res = await run_callback(callback, *args, **kwargs)

		if status:
			return res
