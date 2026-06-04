import os
import subprocess
from pathlib import Path

from bc_fastapi.cli.base_command import BaseCommand


def _read_env_value(env_file: Path, key: str) -> str | None:
    if not env_file.exists():
        return None
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip()
    return None


def _slug_to_identifier(slug: str) -> str:
    return slug.replace("-", "_")


def _generate_password() -> str | None:
    result = subprocess.run(["openssl", "rand", "-hex", "32"], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def _psql(host: str, port: str, admin_user: str, admin_password: str, sql: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PGPASSWORD": admin_password}
    return subprocess.run(
        ["psql", "-h", host, "-p", port, "-U", admin_user, "-c", sql],
        capture_output=True, text=True, env=env,
    )


class CreatePsqlDbCommand(BaseCommand):
    @property
    def name(self) -> str:
        return "Create PostgreSQL database"

    @property
    def description(self) -> str:
        return "Create PostgreSQL DB + user and append credentials to .env"

    @property
    def command(self) -> str:
        return "create-psql-db"

    async def run_command(self):
        env_file = Path.cwd() / ".env"

        product = _read_env_value(env_file, "PRODUCT")
        if not product:
            product = input("  Project slug (e.g. oks-gate): ").strip()
            if not product:
                print("  Project slug cannot be empty.")
                return

        identifier = _slug_to_identifier(product)
        db_name = f"{identifier}_db"
        db_user = f"{identifier}_db_user"

        print(f"  Database : {db_name}")
        print(f"  User     : {db_user}")

        host = input("  Host [localhost]: ").strip() or "localhost"
        port = input("  Port [5432]: ").strip() or "5432"
        admin_user = input("  Admin user [postgres]: ").strip() or "postgres"
        admin_password = input("  Admin password: ").strip()

        db_password = _generate_password()
        if not db_password:
            print("  Failed to generate password via openssl.")
            return

        def psql(sql: str) -> subprocess.CompletedProcess:
            return _psql(host, port, admin_user, admin_password, sql)

        r = psql(f"CREATE USER {db_user} WITH PASSWORD '{db_password}';")
        if r.returncode != 0:
            if "already exists" in r.stderr:
                print(f"  User {db_user} — already exists, skipping")
            else:
                print(f"  Create user failed: {r.stderr.strip()}")
                return
        else:
            print(f"  User {db_user} — created")

        r = psql(f"CREATE DATABASE {db_name} OWNER {db_user};")
        if r.returncode != 0:
            if "already exists" in r.stderr:
                print(f"  Database {db_name} — already exists, skipping")
            else:
                print(f"  Create database failed: {r.stderr.strip()}")
                return
        else:
            print(f"  Database {db_name} — created")

        psql(f"GRANT ALL PRIVILEGES ON DATABASE {db_name} TO {db_user};")

        db_block = (
            f"\n# ── База данных ─────────────────────────────────────────────────────────────\n"
            f"DB__HOST={host}\n"
            f"DB__PORT={port}\n"
            f"DB__USER={db_user}\n"
            f"DB__PASSWORD={db_password}\n"
            f"DB__NAME={db_name}\n"
        )

        if env_file.exists():
            with env_file.open("a", encoding="utf-8") as f:
                f.write(db_block)
            print(f"  .env — DB credentials appended")
        else:
            print("  .env not found. Credentials:")
            for line in db_block.strip().splitlines():
                if not line.startswith("#"):
                    print(f"    {line}")
