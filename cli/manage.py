import os
import sys
import asyncio

from bc_fastapi.cli.base_command import BaseCommand, BaseCommandMeta
from bc_fastapi.cli.common import run_callback


class ManageCLI:
	def __init__(self, app):
		self.app = app
		self.handlers = { command.command: command for command in BaseCommand.all_coomands() }
		self.handlers["help"] = self.help

	def help(self):
		print("\n\033[1m📘 List of available commands:\033[0m\n")

		rows = []

		for cmd_key, handler in self.handlers.items():
			if cmd_key == "help":
				rows.append(("help", "Help", "Show this message"))
				continue

			name = getattr(handler, "name", None)
			if callable(name):
				name = name(handler) if not isinstance(name, property) else name.fget(object.__new__(handler))

			elif isinstance(name, property):
				name = name.fget(object.__new__(handler))

			desc = getattr(handler, "description", None)

			if callable(desc):
				desc = desc(handler) if not isinstance(desc, property) else desc.fget(object.__new__(handler))

			elif isinstance(desc, property):
				desc = desc.fget(object.__new__(handler))

			rows.append((cmd_key, name or "—", desc or "—"))

		max_cmd = max(len(r[0]) for r in rows)
		max_name = max(len(r[1]) for r in rows)
		max_desc = max(len(r[2]) for r in rows)

		print(f"{'COMMAND'.ljust(max_cmd)}  {'NAME'.ljust(max_name)}  DESCRIPTION")
		print("-" * (max_cmd + max_name + max_desc + 6))

		for cmd, name, desc in rows:
			print(f"{cmd.ljust(max_cmd)}  {name.ljust(max_name)}  {desc}")
		print()

	async def run(self):
		if len(sys.argv) < 2:
			print("⚠️ Command not specified. Use: make commands help")
			sys.exit(1)

		command = sys.argv[1].strip().lower()
		handler = self.handlers.get(command)

		if not handler:
			print(f"❌ Unknown team: {command}")
			print("ℹ️  Use: make commands help")
			sys.exit(1)

		async with self.app.router.lifespan_context(self.app):
			os.system("clear")

			print("✅ FastAPI application initialized")

			if hasattr(handler, 'run_command'):
				return await handler.run_command()

			await run_callback(handler)
