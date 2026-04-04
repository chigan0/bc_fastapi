import logging
from pathlib import Path
from typing import Optional
from logging.handlers import QueueHandler

from .handlers import SessionAwareHandler

def build_logger(
	name: str,
	level: int,
	file_path: Path,
	use_queue: bool = True,
	queue_handler: Optional[QueueHandler] = None,
	with_rotation: bool = True,
	filter_name: Optional[str] = None
) -> logging.Logger:
	"""
	Универсальная функция для создания логгера.
	
	- name: имя логгера
	- level: уровень логирования
	- file_path: полный путь к файлу
	- use_queue: использовать ли QueueHandler
	- queue_handler: если use_queue=True — передать сюда QueueHandler
	- with_rotation: использовать ли TimedRotatingFileHandler или обычный FileHandler
	- filter_name: текст фильтра для handler.addFilter
	"""

	base_path = file_path.parent
	file_name = file_path.stem

	if with_rotation:
		handler = SessionAwareHandler(
			base_path=base_path,
			file_name=file_name,
		)
  
	else:
		file_path.parent.mkdir(parents=True, exist_ok=True)
		handler = logging.FileHandler(file_path, encoding="utf-8")

	fmt = logging.Formatter(
		"%(asctime)s [%(levelname)s] %(name)s: %(message)s",
		"%Y-%m-%d %H:%M:%S"
	)
	handler.setFormatter(fmt)

	if filter_name:
		handler.addFilter(logging.Filter(filter_name))

	logger = logging.getLogger(name)
	logger.setLevel(level)
	logger.propagate = False

	if use_queue and queue_handler:
		logger.addHandler(queue_handler)

	else:
		logger.addHandler(handler)

	return logger, handler