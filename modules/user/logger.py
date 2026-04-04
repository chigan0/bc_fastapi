import logging

from bc_fastapi.common.logger import BaseLogger, LoggerSettings

class UserLogger(BaseLogger):
	logger_settings = LoggerSettings(
		file_name="users",
		level=logging.INFO,
	) 
