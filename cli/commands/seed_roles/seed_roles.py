from sqlalchemy import select
from sqlalchemy.orm import selectinload

from bc_fastapi.core.database import async_session_factory
from bc_fastapi.modules.iam.models import Permission, Role
from .roles import SYSTEM_ROLES
from bc_fastapi.cli.base_command import BaseCommand


class SeedRolesCommand(BaseCommand):
    @property
    def name(self) -> str:
        return "Seed roles"

    @property
    def description(self) -> str:
        return "Create or update system roles with their permissions"

    @property
    def command(self) -> str:
        return "seed-roles"

    async def run_command(self):
        async with async_session_factory() as session:
            # Загружаем все permissions из БД
            result = await session.execute(select(Permission))
            all_permissions = {p.name: p for p in result.scalars().all()}

            if not all_permissions:
                print("⚠️  No permissions in database. Run 'seed-permissions' first.")
                return

            # Загружаем существующие роли
            result = await session.execute(
                select(Role).options(selectinload(Role.permissions))
            )
            existing_roles = {r.name: r for r in result.scalars().all()}

            created = []
            updated = []

            for role_name, perm_names in SYSTEM_ROLES.items():
                # admin получает все permissions
                if perm_names is None:
                    perms = list(all_permissions.values())
                else:
                    perms = []
                    missing = []
                    for pn in perm_names:
                        if pn in all_permissions:
                            perms.append(all_permissions[pn])
                        else:
                            missing.append(pn)

                    if missing:
                        print(f"⚠️  Role '{role_name}': permissions not found in DB: {', '.join(missing)}")

                if role_name in existing_roles:
                    role = existing_roles[role_name]
                    role.permissions = perms
                    role.is_system = True
                    updated.append(role_name)
                else:
                    role = Role(name=role_name, is_system=True, permissions=perms)
                    session.add(role)
                    created.append(role_name)

            await session.commit()

        if created:
            print(f"\n✅ Created {len(created)} system roles:")
            for name in created:
                print(f"   + {name}")

        if updated:
            print(f"\n🔄 Updated {len(updated)} existing roles:")
            for name in updated:
                print(f"   ~ {name}")

        if not created and not updated:
            print("\n✅ All system roles are up to date.")
