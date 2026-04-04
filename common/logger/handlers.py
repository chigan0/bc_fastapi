import logging
from pathlib import Path
from typing import Dict, Optional
from logging.handlers import TimedRotatingFileHandler


class SessionAwareHandler(TimedRotatingFileHandler):
	"""
	Handler that routes logs to session-specific files based on record.session_id.

	If record.session_id is set:
		→ writes to base_path/session_id/file_name.log
	Otherwise:
		→ writes to base_path/file_name.log (default)
	"""

	def __init__(
		self,
		base_path: Path,
		file_name: str,
		when: str = "midnight",
		interval: int = 1,
		backup_count: int = 14,
		encoding: str = "utf-8",
	):
		self.base_path = base_path
		self.file_name = file_name
		self._when = when
		self._interval = interval
		self._backup_count = backup_count
		self._encoding = encoding

		# Cache for session file handlers
		self._session_handlers: Dict[str, TimedRotatingFileHandler] = {}

		# Default file path
		default_path = base_path / f"{file_name}.log"
		default_path.parent.mkdir(parents=True, exist_ok=True)

		super().__init__(
			default_path,
			when=when,
			interval=interval,
			backupCount=backup_count,
			encoding=encoding,
		)

	def _get_session_handler(self, session_id: str) -> TimedRotatingFileHandler:
		"""Get or create handler for specific session."""
  
		if session_id in self._session_handlers:
			return self._session_handlers[session_id]

		session_path = self.base_path / session_id / f"{self.file_name}.log"
		session_path.parent.mkdir(parents=True, exist_ok=True)

		handler = TimedRotatingFileHandler(
			session_path,
			when=self._when,
			interval=self._interval,
			backupCount=self._backup_count,
			encoding=self._encoding,
		)
		handler.setFormatter(self.formatter)

		self._session_handlers[session_id] = handler
		return handler

	def emit(self, record: logging.LogRecord):
		session_id: Optional[str] = getattr(record, "session_id", None)

		if session_id is None:
			super().emit(record)
   
		else:
			handler = self._get_session_handler(session_id)
			handler.emit(record)

	def close(self):
		"""Close all handlers including session handlers."""
  
		for handler in self._session_handlers.values():
			handler.close()
   
		self._session_handlers.clear()
		super().close()
