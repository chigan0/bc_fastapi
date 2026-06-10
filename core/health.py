class HealthCheckError(Exception):
    def __init__(self, name: str, message: str, data: dict | None = None):
        super().__init__(message)
        self.name = name
        self.data = data or {}
