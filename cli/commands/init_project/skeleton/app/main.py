from pathlib import Path

from bc_fastapi.main import init_core_bc
from app.core.settings import AppSettings

settings = AppSettings()
app = init_core_bc(
	settings=settings,
	modules_path=Path(__file__).resolve().parent / "modules",
	modules_prefix="app.modules",
)
