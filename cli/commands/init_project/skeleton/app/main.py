from app.core.settings import AppSettings
from bc_fastapi.core.settings import init_settings, get_settings

init_settings(AppSettings)

from bc_fastapi.main import init_core_bc

app = init_core_bc(
	settings=get_settings(),
	g_router_prefix="/api"
)
