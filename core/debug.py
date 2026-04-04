import logging
from pprint import pformat, pprint
from typing import Optional

from bc_fastapi.core.settings import get_settings

def debug_print(
	*args,
	label: str = "",
	char: str = "*",
	width: int = 50,
	logger: Optional[logging.Logger] = None
) -> None:
	"""
	Печатает текст в рамке для отладки.

	Args:
		*args: Данные для вывода
		label: Заголовок блока
		char: Символ для рамки
		width: Ширина рамки
		logger: Если передан — дополнительно пишем в лог
	"""
	debug = get_settings().debug
 
	if not debug and logger is None:
		return

	line = char * width
	header = f" {label} " if label else ""
	header_line = header.center(width, char)

	# Форматируем содержимое для логгера
	content_lines = []
	for arg in args:
		if isinstance(arg, str):
			content_lines.append(arg)
		else:
			content_lines.append(pformat(arg))

	content = "\n".join(content_lines)

	# Вывод в консоль (если DEBUG)
	if debug:
		print(f"\n{header_line}")
		for arg in args:
			if isinstance(arg, str):
				print(arg)
			else:
				pprint(arg)
		print(f"{line}\n")

	# Вывод в логгер (если передан)
	if logger:
		log_message = f"\n{header_line}\n{content}\n{line}"
		logger.info(log_message)
