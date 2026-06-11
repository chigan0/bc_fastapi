"""
Standalone project initializer. Works without app, FastAPI, or DB.

Usage:
    python3 -m bc_fastapi.cli.init_project_standalone
"""
import random
from pathlib import Path


SKELETON_DIR = Path(__file__).resolve().parent / "commands" / "init_project" / "skeleton"


def main():
	project_name = input("Project name (e.g. OKS Pulse): ").strip()
	if not project_name:
		print("Project name cannot be empty.")
		return

	project_slug = input("Project slug (e.g. oks-pulse): ").strip().lower()
	if not project_slug:
		project_slug = project_name.lower().replace(" ", "-")

	random_port = str(random.randint(8000, 9999))

	target = Path.cwd()

	if (target / "app" / "main.py").exists():
		print(f"app/main.py already exists in {target}. Aborting.")
		return

	for src_file in SKELETON_DIR.rglob("*"):
		if src_file.is_dir():
			continue

		rel = src_file.relative_to(SKELETON_DIR)
		dst = target / rel

		if dst.exists():
			print(f"  skip {rel} (already exists)")
			continue

		dst.parent.mkdir(parents=True, exist_ok=True)
		content = src_file.read_text(encoding="utf-8")
		content = content.replace("{{PROJECT_NAME}}", project_name)
		content = content.replace("{{PROJECT_SLUG}}", project_slug)
		content = content.replace("{{RANDOM_PORT}}", random_port)
		dst.write_text(content, encoding="utf-8")
		print(f"  + {rel}")

	print(f"\nProject '{project_name}' initialized!")
	print(f"\nNext steps:")
	print(f"  1. cp env.example .env        # fill in your values")
	print(f"  2. make install")
	print(f"  3. alembic revision --autogenerate -m 'init'")
	print(f"  4. alembic upgrade head")
	print(f"  5. make commands seed-permissions")
	print(f"  6. make commands seed-roles")
	print(f"  7. make commands create-user")
	print(f"  8. make run")


if __name__ == "__main__":
	main()
