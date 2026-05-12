from contextvars import ContextVar
from typing import Any

# Set automatically by JWTValidator on every authenticated request.
# Access via current_token.get() — returns None on unauthenticated requests.
current_token: ContextVar[Any] = ContextVar("current_token", default=None)
