import secrets
import time
from typing import Any


class CodeRegistry:
    """
    Restr one-time codes with TTL.
    Хранит коды на уровне класса (in-memory, singleton-like).
    Интерфейс готов под замену на Redis.
    """
    _codes: dict[str, tuple[float, Any]] = {}

    def __init__(self, ttl: int = 60):
        self.ttl = ttl

    def issue(self, payload: Any = None, *, nbytes: int = 32) -> str:
        """Создаёт одноразовый код, привязывает к нему payload."""
        self._cleanup()
        code = secrets.token_urlsafe(nbytes)
        self._codes[code] = (time.time(), payload)
        return code

    def consume(self, code: str) -> Any | None:
        """Забирает payload по коду и удаляет его. Возвращает None если код невалиден или истёк."""
        entry = self._codes.pop(code, None)
        if entry is None:
            return None

        created_at, payload = entry
        
        if time.time() - created_at > self.ttl:
            return None

        return payload

    def _cleanup(self):
        now = time.time()
        self._codes = {
            c: e for c, e in self._codes.items()
            if now - e[0] < self.ttl
        }
