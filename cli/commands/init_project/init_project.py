import random
import shutil
import subprocess
from pathlib import Path

from bc_fastapi.cli.base_command import BaseCommand
from bc_fastapi.cli.common import loop_input
from bc_fastapi.utils.gen import generate_number, GenMode


class InitProjectCommand(BaseCommand):
	@property
	def name(self) -> str:
		return "Init project"

	@property
	def description(self) -> str:
		return "Generate project skeleton from bc_fastapi template"

	@property
	def command(self) -> str:
		return "init-project"

	@staticmethod
	def _ask_copy_env():
		answer = input("  Copy env.example → .env? [y/n]: ").strip().lower()
		if answer in ("y", "yes"):
			return True, True
		if answer in ("n", "no"):
			return True, False
		print("  Please enter y or n.")
		return False, None

	async def run_command(self):
		project_name = input("Project name (e.g. OKS Pulse): ").strip()
		if not project_name:
			print("Project name cannot be empty.")
			return

		project_slug = input("Project slug (e.g. oks-pulse): ").strip().lower()
		if not project_slug:
			project_slug = project_name.lower().replace(" ", "-")

		random_port = str(random.randint(8000, 9999))

		target = Path.cwd()
		skeleton = Path(__file__).parent / "skeleton"

		# Проверяем что app/ ещё не существует
		if (target / "app" / "main.py").exists():
			print(f"app/main.py already exists in {target}. Aborting.")
			return

		# Копируем скелет
		for src_file in skeleton.rglob("*"):
			if src_file.is_dir():
				continue

			rel = src_file.relative_to(skeleton)
			dst = target / rel

			# Не перезаписываем существующие файлы
			if dst.exists():
				print(f"  skip {rel} (already exists)")
				continue

			dst.parent.mkdir(parents=True, exist_ok=True)
			content = src_file.read_text(encoding="utf-8")
			content = content.replace("{{PROJECT_NAME}}", project_name)
			content = content.replace("{{PROJECT_SLUG}}", project_slug)
			content = content.replace("{{RANDOM_PORT}}", random_port)
			content = content.replace("{{OAUTH_SECRET_KEY}}", generate_number("BC", length=40, mode=GenMode.MIX))
			dst.write_text(content, encoding="utf-8")
			print(f"  + {rel}")

		# git init
		if not (target / ".git").exists():
			result = subprocess.run(["git", "init", str(target)], capture_output=True, text=True)
			if result.returncode == 0:
				print("\n  git init — done")
			else:
				print(f"\n  git init failed: {result.stderr.strip()}")
		else:
			print("\n  git init — skipped (already a repo)")

		# .env
		env_example = target / "env.example"
		env_file = target / ".env"
		if env_file.exists():
			print("  .env — skipped (already exists)")
		elif env_example.exists():
			if await loop_input(self._ask_copy_env):
				shutil.copy(env_example, env_file)
				print("  .env — created, fill in your values")
		else:
			print("  env.example not found, skipping .env setup")

		print(f"\nProject '{project_name}' initialized!")
		print(f"\nNext steps:")
		print(f"  1. Fill in .env values")
		print(f"  2. make install")
		print(f"  3. alembic revision --autogenerate -m 'init'")
		print(f"  4. alembic upgrade head")
		print(f"  5. make commands seed-permissions")
		print(f"  6. make commands seed-roles")
		print(f"  7. make commands create-user")
		print(f"  8. make run")
