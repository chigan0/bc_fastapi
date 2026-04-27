import shutil
from pathlib import Path

from bc_fastapi.cli.base_command import BaseCommand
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

	async def run_command(self):
		project_name = input("Project name (e.g. OKS Pulse): ").strip()
		if not project_name:
			print("Project name cannot be empty.")
			return

		project_slug = input("Project slug (e.g. oks-pulse): ").strip().lower()
		if not project_slug:
			project_slug = project_name.lower().replace(" ", "-")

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
			content = content.replace("{{OAUTH_SECRET_KEY}}", generate_number("BC", length=40, mode=GenMode.MIX))
			dst.write_text(content, encoding="utf-8")
			print(f"  + {rel}")

		print(f"\nProject '{project_name}' initialized!")
		print(f"\nNext steps:")
		print(f"  1. cp env.example .env  # fill in your values")
		print(f"  2. make install")
		print(f"  3. alembic revision --autogenerate -m 'init'")
		print(f"  4. alembic upgrade head")
		print(f"  5. make commands seed-permissions")
		print(f"  6. make commands seed-roles")
		print(f"  7. make commands create-user")
		print(f"  8. make run")
