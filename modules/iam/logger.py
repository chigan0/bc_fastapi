import logging

from bc_fastapi.common.logger import BaseLogger, LoggerSettings

class IamLogger(BaseLogger):
	logger_settings = LoggerSettings(
		file_name="iam",
		level=logging.INFO,
	)
