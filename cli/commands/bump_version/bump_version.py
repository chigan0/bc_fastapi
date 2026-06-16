import subprocess
from pathlib import Path

from bc_fastapi.cli.base_command import BaseCommand
from bc_fastapi.cli.common import loop_input


def _parse_version(version: str) -> tuple[int, int, int]:
	parts = version.strip().split(".")
	if len(parts) != 3 or not all(p.isdigit() for p in parts):
		raise ValueError(f"Invalid semver: {version!r}")
	return int(parts[0]), int(parts[1]), int(parts[2])


def _bump(major: int, minor: int, patch: int, bump_type: str) -> tuple[int, int, int]:
	if bump_type == "major":
		return major + 1, 0, 0
	if bump_type == "minor":
		return major, minor + 1, 0
	return major, minor, patch + 1


def _ask_bump_type() -> tuple[bool, str]:
	value = input("  Bump type [major/minor/fix]: ").strip().lower()
	if value in ("major", "minor", "fix"):
		return True, value
	print("  Unknown type. Use: major, minor, fix")
	return False, value


def _ask_yes_no(prompt: str) -> tuple[bool, bool]:
	answer = input(prompt).strip().lower()
	return True, answer in ("y", "yes")


class BumpVersionCommand(BaseCommand):
	@property
	def name(self) -> str:
		return "Bump version"

	@property
	def description(self) -> str:
		return "Bump major / minor / fix version in VERSION file"

	@property
	def command(self) -> str:
		return "bump-version"

	async def run_command(self):
		version_file = Path.cwd() / "VERSION"

		if version_file.exists():
			current = version_file.read_text().strip()
		else:
			current = "0.1.0"
			print(f"  VERSION not found, starting from {current}")

		try:
			major, minor, patch = _parse_version(current)
		except ValueError as e:
			print(f"  {e}")
			return

		print(f"  Current version: {current}")
		bump_type = await loop_input(_ask_bump_type)

		major, minor, patch = _bump(major, minor, patch, bump_type)
		new_version = f"{major}.{minor}.{patch}"

		version_file.write_text(f"{new_version}\n", encoding="utf-8")
		print(f"  VERSION: {current} → {new_version}")

		create_tag = await loop_input(_ask_yes_no, "  Create git tag? [y/N]: ")
		if not create_tag:
			return

		cwd = Path.cwd()

		add_result = subprocess.run(
			["git", "add", str(version_file)],
			capture_output=True, text=True, cwd=cwd,
		)
		if add_result.returncode != 0:
			print(f"  git add failed: {add_result.stderr.strip()}")
			return

		commit_result = subprocess.run(
			["git", "commit", "-m", f"bump version to {new_version}"],
			capture_output=True, text=True, cwd=cwd,
		)
		if commit_result.returncode != 0:
			print(f"  git commit failed: {commit_result.stderr.strip()}")
			return

		tag = f"v{new_version}"
		tag_result = subprocess.run(["git", "tag", tag], capture_output=True, text=True, cwd=cwd)
		if tag_result.returncode != 0:
			print(f"  git tag failed: {tag_result.stderr.strip()}")
			return

		print(f"  git tag {tag} — created")

		push = await loop_input(_ask_yes_no, "  Push to origin? [y/N]: ")
		if push:
			subprocess.run(["git", "push", "origin", "HEAD", tag], cwd=cwd)
