import logging, time, functools, inspect
from pathlib import Path
from dataclasses import dataclass
from typing import Optional, List, Type, Callable
from logging.handlers import QueueHandler

from bc_fastapi.core.settings import get_settings
from bc_fastapi.core.client_ip import get_client_ip
from .context import SessionFilter
from .common import build_logger


def _safe_get_ip() -> str:
	try:
		return get_client_ip().resolved
	except Exception:
		return "unknown"

_LOGGER_REGISTRY: List[Type["BaseLogger"]] = []

def get_logger_registry():
	return _LOGGER_REGISTRY


@dataclass
class LoggerSettings:
	file_name: str
	level: int = logging.INFO
	subdir: Optional[str] = None

	@property
	def base_path(self) -> Path:
		return Path(get_settings().logger_base_path)

	@property
	def full_dir(self) -> Path:
		return self.base_path / self.subdir if self.subdir else self.base_path

	@property
	def full_path(self) -> Path:
		return self.full_dir / f"{self.file_name}.log"


class BaseLogger:
	logger_settings: LoggerSettings
	log: logging.Logger
	_logger: Optional[logging.Logger] = None
	_initialized: bool = False

	def __init_subclass__(cls, **kwargs):
		super().__init_subclass__(**kwargs)

		if cls.__name__ == "BaseLogger":
			return

		if not hasattr(cls, "logger_settings") or not isinstance(cls.logger_settings, LoggerSettings):
			raise TypeError(f"{cls.__name__} must have 'logger_settings' of type LoggerSettings")

		if not cls.logger_settings.file_name:
			raise ValueError(f"{cls.__name__}.logger_settings.file_name is empty")

		_LOGGER_REGISTRY.append(cls)

	@classmethod
	def is_initialized(cls):
		return cls._initialized

	@classmethod
	def init_logger(cls, queue_handler: QueueHandler):
		if cls._initialized:
			return

		s = cls.logger_settings

		logger, file_handler = build_logger(
			name=s.file_name,
			level=s.level,
			file_path=s.full_path,
			use_queue=True,
			queue_handler=queue_handler,
			with_rotation=True,
			filter_name=s.file_name,
		)

		# Add SessionFilter to capture session_id before queue
		logger.addFilter(SessionFilter())

		cls._logger = logger
		cls.log = logger
		cls._initialized = True

		return file_handler

	@staticmethod
	def _mask_kwargs(kwargs: dict, hidden_params: list[str]) -> dict:
		if not hidden_params or not kwargs:
			return kwargs

		return {
			k: "***" if k in hidden_params else v
			for k, v in kwargs.items()
		}

	@classmethod
	def _log_start(
		cls,
		trace_name: str,
		args: tuple,
		kwargs: dict,
		log_args: bool,
		log_kwargs: bool,
		hidden_params: list[str]
	):
		ip = _safe_get_ip()
		args_part = f" args={args}" if log_args else ""
		kwargs_part = ""

		if log_kwargs:
			masked = cls._mask_kwargs(kwargs, hidden_params)
			kwargs_part = f" kwargs={masked}"

		cls.log.info(f"[TRACE:{trace_name}] ▶ START ip={ip}{args_part}{kwargs_part}")

	@classmethod
	def _log_end(
		cls,
		trace_name: str,
		start_time: float
	):
		duration = (time.perf_counter() - start_time) * 1000
		cls.log.info(f"[TRACE:{trace_name}] ◀ END {duration:.2f}ms")

	@classmethod
	def trace(
		cls,
		name: str = None,
		log_args: bool = False,
		log_kwargs: bool = False,
		hidden_params: list[str] = None,
	):
		def decorator(func: Callable):
			trace_name = name or func.__name__

			if inspect.iscoroutinefunction(func):
				@functools.wraps(func)
				async def async_wrapper(*args, **kwargs):
					cls._log_start(trace_name, args, kwargs, log_args, log_kwargs, hidden_params)
					start = time.perf_counter()

					try:
						return await func(*args, **kwargs)

					finally:
						cls._log_end(trace_name, start)
				return async_wrapper

			else:
				@functools.wraps(func)
				def sync_wrapper(*args, **kwargs):
					cls._log_start(trace_name, args, kwargs, log_args, log_kwargs, hidden_params)
					start = time.perf_counter()

					try:
						return func(*args, **kwargs)

					finally:
						cls._log_end(trace_name, start)

				return sync_wrapper

		return decorator
