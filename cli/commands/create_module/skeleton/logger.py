import logging

from bc_fastapi.common.logger import BaseLogger, LoggerSettings

class {{MODULE_NAME.capitalize}}Logger(BaseLogger):
	logger_settings = LoggerSettings(
		file_name="{{MODULE_NAME}}",
		level=logging.INFO,
	)
