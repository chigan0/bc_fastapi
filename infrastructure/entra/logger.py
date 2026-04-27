import logging

from bc_fastapi.common.logger import BaseLogger, LoggerSettings

class EntraLogger(BaseLogger):
	logger_settings = LoggerSettings(
		file_name="entra",
		level=logging.INFO,
	)
