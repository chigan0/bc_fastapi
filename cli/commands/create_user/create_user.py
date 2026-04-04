import getpass

from bc_fastapi.core.database import async_session_factory
from bc_fastapi.modules.user.services import UserService
from bc_fastapi.modules.user.dto.api import UserRegisterInput
from bc_fastapi.cli.base_command import BaseCommand


class CreateUserCommand(BaseCommand):
    @property
    def name(self) -> str:
        return "Create user"

    @property
    def description(self) -> str:
        return "Создать пользователя интерактивно (email, пароль, ФИО, superuser)"

    @property
    def command(self) -> str:
        return "create-user"

    async def run_command(self):
        print("\n👤 Создание пользователя\n")

        email = self._ask("Email: ").strip().lower()
        if not email:
            print("❌ Email не может быть пустым.")
            return

        password = self._ask_password()
        if not password:
            print("❌ Пароль не может быть пустым.")
            return

        first_name = self._ask("Имя (Enter — пропустить): ").strip() or None
        last_name  = self._ask("Фамилия (Enter — пропустить): ").strip() or None

        is_superuser = self._ask_bool("Суперпользователь? [y/N]: ")

        print()

        user_data = UserRegisterInput(
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            is_superuser=is_superuser,
        )

        async with async_session_factory() as session:
            service = UserService(session)
            user = await service.register_user(user_data)

        print(f"✅ Пользователь создан: id={user.id}  email={user.email}  superuser={user.is_superuser}")

    # ── helpers ──────────────────────────────────────────────────────────────

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt)

    @staticmethod
    def _ask_password() -> str:
        while True:
            password = getpass.getpass("Пароль: ")
            confirm  = getpass.getpass("Повторите пароль: ")
            if password == confirm:
                return password
            print("⚠️  Пароли не совпадают, попробуй снова.\n")

    @staticmethod
    def _ask_bool(prompt: str) -> bool:
        return input(prompt).strip().lower() in ("y", "yes", "д", "да")
