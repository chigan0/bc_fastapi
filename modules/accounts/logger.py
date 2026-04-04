import logging

from bc_fastapi.common.logger import BaseLogger, LoggerSettings

class AccountsLogger(BaseLogger):
	logger_settings = LoggerSettings(
		file_name="accounts",
		level=logging.INFO,
	)
