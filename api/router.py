from typing import Optional

from fastapi import APIRouter

from bc_fastapi.utils.autodiscover import autodiscover_routers

def g_init_router(prefix: Optional[str] = None):
	g_router = APIRouter(prefix=prefix or "")

	for _router in autodiscover_routers():
		g_router.include_router(_router)

	return g_router

