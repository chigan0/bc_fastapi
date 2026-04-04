from queue import Queue
from typing import Optional
from logging.handlers import QueueHandler, QueueListener

from .base import get_logger_registry

class LoggerManager():
	_global_listener: Optional[QueueListener] = None
	_initialized: bool = False 
    
	@classmethod
	def init_all(cls, maxsize: int = 1_500_000):
		if cls._initialized:
			return
     
		global_queue = Queue(maxsize=maxsize)
		global_queue_handler = QueueHandler(global_queue) 

		file_handlers = []

		for logger_cls in get_logger_registry():
			fh = logger_cls.init_logger(global_queue_handler) 
			file_handlers.append(fh)

		listener = QueueListener(global_queue, *file_handlers)
		listener.start()

		cls._global_listener = listener
		cls._initialized = True

	@classmethod
	def stop_all(cls):
		listener = getattr(cls, "_global_listener", None)

		if listener and listener._thread:
			if listener._thread and listener._thread.is_alive():
				listener.stop()
 
 