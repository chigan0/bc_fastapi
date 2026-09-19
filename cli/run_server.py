import uvicorn, os
from dotenv import load_dotenv

load_dotenv()

from bc_fastapi.core.settings import BASE_DIR

def run_server(app_path: str = "app.main:app"):
	host = os.environ.get("HOST", "127.0.0.1")
	port = int(os.environ.get("PORT", 8000))
	debug = bool(os.environ.get("DEBUG", False))

	uvicorn.run( 
		app_path,
		app_dir=BASE_DIR,
		host=host,
		port=port,
		env_file=".env",
		reload=debug
	)
