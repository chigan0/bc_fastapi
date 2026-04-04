import logging
import contextvars
from typing import Optional

_session_id_ctx: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
	"session_id",
	default=None
)

def get_session_id() -> Optional[str]:
	return _session_id_ctx.get()

def set_session_id(session_id: str) -> contextvars.Token:
	return _session_id_ctx.set(session_id)

def reset_session_id(token: contextvars.Token):
	_session_id_ctx.reset(token)


class SessionContext:
	"""
	Context manager for session-scoped logging.

	Usage:
		with SessionContext("chat-123"):
			OrderLogger.log.info("test")

		async with SessionContext("chat-123"):
			OrderLogger.log.info("test")
	"""

	def __init__(self, session_id: str):
		self.session_id = session_id
		self.token: Optional[contextvars.Token] = None

	def __enter__(self):
		self.token = set_session_id(self.session_id)
		return self

	def __exit__(self, exc_type, exc_val, exc_tb):
		if self.token:
			reset_session_id(self.token)

	async def __aenter__(self):
		self.__enter__()
		return self

	async def __aexit__(self, exc_type, exc_val, exc_tb):
		self.__exit__(exc_type, exc_val, exc_tb)


class SessionFilter(logging.Filter):
	"""
	Filter that adds session_id to LogRecord
	Must be added to logger BEFORE QueueHandler to capture context.
	"""

	def filter(self, record: logging.LogRecord) -> bool:
		record.session_id = get_session_id()
		return True
