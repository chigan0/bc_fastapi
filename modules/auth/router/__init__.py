from fastapi import APIRouter

from .auth import router as auth_router
from .api_keys import router as api_keys_router

module_router = APIRouter()
module_router.include_router(auth_router)
module_router.include_router(api_keys_router)

__all__ = ("auth_router", "api_keys_router", "module_router")