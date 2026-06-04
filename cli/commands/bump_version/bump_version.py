import subprocess
from pathlib import Path

from bc_fastapi.cli.base_command import BaseCommand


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
        bump_type = input("  Bump type [major/minor/fix]: ").strip().lower()

        if bump_type not in ("major", "minor", "fix"):
            print("  Unknown type. Use: major, minor, fix")
            return

        major, minor, patch = _bump(major, minor, patch, bump_type)
        new_version = f"{major}.{minor}.{patch}"

        version_file.write_text(f"{new_version}\n", encoding="utf-8")
        print(f"  VERSION: {current} → {new_version}")

        answer = input("  Create git tag? [y/N]: ").strip().lower()
        if answer not in ("y", "yes"):
            return

        tag = f"v{new_version}"
        result = subprocess.run(["git", "tag", tag], capture_output=True, text=True, cwd=Path.cwd())
        if result.returncode != 0:
            print(f"  git tag failed: {result.stderr.strip()}")
            return

        print(f"  git tag {tag} — created")

        push = input("  Push tag to origin? [y/N]: ").strip().lower()
        if push in ("y", "yes"):
            subprocess.run(["git", "push", "origin", tag], cwd=Path.cwd())
