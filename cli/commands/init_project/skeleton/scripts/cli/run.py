import asyncio

from app.main import app
from bc_fastapi.cli import ManageCLI
from bc_fastapi.cli.commands import *
from scripts.cli.commands import *


if __name__ == "__main__":
	manage_cli = ManageCLI(app)
	asyncio.run(manage_cli.run())
