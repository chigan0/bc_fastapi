from sqlalchemy import select

from bc_fastapi.core.database import async_session_factory
from bc_fastapi.common.security.registry import PermissionRegistry
from bc_fastapi.modules.iam.models import Permission
from bc_fastapi.utils.module_loader import iter_submodules
from bc_fastapi.cli.base_command import BaseCommand


class SeedPermissionsCommand(BaseCommand):
    @property
    def name(self) -> str:
        return "Seed permissions"

    @property
    def description(self) -> str:
        return "Sync module permissions to the database"

    @property
    def command(self) -> str:
        return "seed-permissions"

    async def run_command(self):
        list(iter_submodules("permissions"))

        all_perms = PermissionRegistry.get_all()
        if not all_perms:
            print("⚠️  Registry is empty — no module declared permissions.")
            return

        print(f"📦 Found {len(all_perms)} permissions in registry:")
        for perm in sorted(all_perms):
            print(f"   • {perm}")

        async with async_session_factory() as session:
            result = await session.execute(select(Permission.name))
            existing = set(result.scalars().all())

            new_perms = set(all_perms) - existing
            if not new_perms:
                print("\n✅ Database is up to date, no new permissions.")
                return

            for perm_name in sorted(new_perms):
                session.add(Permission(name=perm_name))

            await session.commit()

        print(f"\n✅ Added {len(new_perms)} new permissions:")
        for perm in sorted(new_perms):
            print(f"   + {perm}")
