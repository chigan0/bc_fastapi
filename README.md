# BC FastAPI

Backend-фреймворк на базе FastAPI. Готовая инфраструктура для быстрого запуска проектов: авторизация, управление пользователями, роли и права, CRUD-генерация, CLI-утилиты.

## Что внутри

| Модуль | Описание |
|---|---|
| `core/` | Settings (Pydantic), Database (SQLAlchemy async), Mixins (UUID, Timestamps, SoftDelete, RefNumber) |
| `common/` | BaseRepository, BaseCrudService, CrudRouter с фильтрами и пагинацией |
| `common/security/` | JWT (PyJWT), Argon2 хеширование, Permission система |
| `common/logger/` | Async логирование с session-aware routing |
| `modules/auth/` | Регистрация, логин, JWT access/refresh, Microsoft OAuth |
| `modules/user/` | CRUD пользователей, аватарки |
| `modules/iam/` | Роли, permissions, назначение ролей |
| `modules/accounts/` | Управление аккаунтами, блокировка |
| `infrastructure/` | HTTP-клиенты, OpenAI/Azure LLM, файловое хранилище |
| `cli/` | CLI-движок, команды: create-module, create-user, seed-roles, seed-permissions, init-project |

## Быстрый старт (новый проект)

```bash
# 1. Создай папку проекта
mkdir my-project && cd my-project

# 2. Склонируй bc_fastapi
git clone git@github.com:chigan0/bc_fastapi.git

# 3. Создай виртуальное окружение (нужно для standalone)
python3 -m venv .venv && source .venv/bin/activate

# 4. Сгенерируй скелет проекта
python3 -m bc_fastapi.cli.init_project_standalone

# 5. Установи зависимости
make install

# 6. Настрой окружение
cp env.example .env
# Заполни DB, OAuth, Microsoft ключи в .env

# 7. Инициализируй БД
alembic revision --autogenerate -m "init"
alembic upgrade head

# 8. Начальные данные
make commands seed-permissions
make commands seed-roles
make commands create-user

# 9. Запуск
make run
```

## Структура сгенерированного проекта

```
my-project/
├── bc_fastapi/         # этот фреймворк (git clone)
├── app/
│   ├── main.py         # init_core_bc(settings)
│   ├── core/
│   │   └── settings.py # AppSettings(CoreSettings)
│   └── modules/        # твои модули
├── alembic/
│   └── env.py          # видит модели bc_fastapi + app
├── scripts/cli/
│   ├── run.py          # CLI-движок
│   └── commands/       # твои CLI-команды
├── run.py              # uvicorn launcher
├── Makefile
├── req.txt             # -r bc_fastapi/req.txt + свои
└── .env
```

## Использование в проекте

### Settings (расширение)

```python
# app/core/settings.py
from bc_fastapi.core.settings import CoreSettings

class AppSettings(CoreSettings):
    product: str = "my-project"
    project_name: str = "My Project"
    telegram_token: str = ""  # свои поля
```

### Main (точка входа)

```python
# app/main.py
from pathlib import Path
from bc_fastapi.main import init_core_bc
from app.core.settings import AppSettings

settings = AppSettings()
app = init_core_bc(
    settings=settings,
    modules_path=Path(__file__).resolve().parent / "modules",
    modules_prefix="app.modules",
    g_router_prefix="/api/v1",
)
```

### Extra lifespan (свои события при старте/остановке)

```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def app_lifespan(app):
    # startup
    print("My app started")
    yield
    # shutdown

app = init_core_bc(
    settings=settings,
    extra_lifespan=app_lifespan,
    ...
)
```

### Создание модуля

```bash
make commands create-module
# Введи имя модуля — получишь готовый скелет:
# app/modules/my_module/ с router, service, repo, models, dto, permissions
```

### Модели (mixins)

```python
from bc_fastapi.core.database import Base
from bc_fastapi.core.database.mixins import UUIDMixin, TimestampMixin, SoftDeleteMixin

class Order(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "orders"
    title = Column(String, nullable=False)
```

### CRUD (автогенерация роутов)

```python
from bc_fastapi.common.crud import CrudRouter, BaseCrudService

class OrderService(BaseCrudService[Order, OrderCreate, OrderUpdate]):
    pass

class OrderRouter(CrudRouter):
    prefix = "/orders"
    tags = ["Orders"]
    service = OrderService
```

### Permissions

```python
from bc_fastapi.common.security.registry import ModulePermissions, auto

class OrderPerms(ModulePermissions):
    module = "orders"
    CREATE = auto()    # "orders:create"
    VIEW = auto()      # "orders:view"
    UPDATE = auto()    # "orders:update"
    DELETE = auto()    # "orders:delete"
```

## CLI-команды

```bash
make commands help              # список всех команд
make commands create-module     # создать новый модуль
make commands create-user       # создать пользователя
make commands seed-permissions  # загрузить permissions в БД
make commands seed-roles        # создать роли
make commands init              # всё вместе (permissions + roles + seed data)
```

## Обновление bc_fastapi

```bash
cd bc_fastapi
git pull
cd ..
# Готово — проект использует обновлённую версию
```

## Требования

- Python 3.11+
- PostgreSQL
- Зависимости в `bc_fastapi/req.txt`
