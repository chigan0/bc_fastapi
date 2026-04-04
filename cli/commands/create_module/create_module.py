import shutil
from pathlib import Path

from bc_fastapi.cli.base_command import BaseCommand


class CreateAppModule(BaseCommand):
	@property
	def name(self) -> str:
		return "Create new app module"

	@property
	def description(self) -> str:
		return "Create a new app module (feature or core)"

	@property
	def command(self) -> str:
		return "create-module"

	async def run_command(self):
		module_name = input("🔧 Enter module name: ").strip()

		if not module_name:
			print("⚠️ Module name cannot be empty.")
			return

		is_core = input("🔒 Core module (no router)? [y/N]: ").strip().lower() in ("y", "yes")

		base_path = Path("app/modules") / module_name
		skeleton_path = Path(__file__).parent / "skeleton"

		if base_path.exists():
			print(f"⚠️ Module '{module_name}' already exists at {base_path}")
			return

		shutil.copytree(skeleton_path, base_path)

		# Replace placeholders
		for file in base_path.rglob("*"):
			if file.is_file():
				content = file.read_text(encoding="utf-8")
				content = content.replace("{{MODULE_NAME}}", module_name)
				content = content.replace("{{MODULE_NAME.capitalize}}", module_name.capitalize())
				file.write_text(content, encoding="utf-8")

		if is_core:
			# Remove router — core modules don't expose API routes
			router_file = base_path / "router.py"
			if router_file.exists():
				router_file.unlink()

			# Set __core_module__ flag
			init_file = base_path / "__init__.py"
			content = init_file.read_text(encoding="utf-8")
			init_file.write_text(f"__core_module__ = True\n\n{content}", encoding="utf-8")

			print(f"✅ Core module '{module_name}' created at {base_path}")
		else:
			print(f"✅ Module '{module_name}' created at {base_path}")
