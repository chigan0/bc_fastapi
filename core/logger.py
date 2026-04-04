from bc_fastapi.common.logger import BaseLogger, LoggerSettings

class CoreLogger(BaseLogger):
	logger_settings = LoggerSettings(file_name="core_logger")  
