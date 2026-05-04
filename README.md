# BC FastAPI

Backend-фреймворк на базе FastAPI. Готовая инфраструктура для быстрого запуска проектов: авторизация, роли и права, CRUD-генерация, CLI-утилиты.

## Что внутри

| Модуль | Описание |
|---|---|
| `core/` | Settings (Pydantic), Database (SQLAlchemy async), Mixins (UUID, Timestamps, SoftDelete, RefNumber) |
| `common/crud/` | BaseRepository, BaseCrudService, CrudRouter с фильтрами и пагинацией |
| `common/security/` | JWT ES256 (PyJWT), Argon2 хеширование, Permission система, JWKS |
| `common/logger/` | Async логирование с session-aware routing |
| `infrastructure/entra/` | Microsoft Entra ID (OAuth SSO) |
| `infrastructure/http/` | Async HTTP-клиент |
| `infrastructure/storage/` | Файловое хранилище (LocalStorage) |
| `cli/` | CLI-движок, команды: create-module, init-project |
| `api/` | BCRouter, BCApiRouter, autodiscover роутеров |

## Быстрый старт (новый проект)

```bash
# 1. Создай папку проекта
mkdir my-project && cd my-project

# 2. Склонируй bc_fastapi
git clone git@github.com:chigan0/bc_fastapi.git

# 3. Создай виртуальное окружение
python3 -m venv .venv && source .venv/bin/activate

# 4. Сгенерируй скелет проекта
python3 -m bc_fastapi.cli.init_project_standalone

# 5. Установи зависимости
make install

# 6. Настрой окружение
cp env.example .env
# Раскомментируй и заполни нужные секции

# 7. Запуск
make run
```

## Структура сгенерированного проекта

```
my-project/
├── bc_fastapi/         # этот фреймворк (git clone)
├── app/
│   ├── main.py         # точка входа
│   ├── core/
│   │   └── settings.py # AppSettings(CoreSettings)
│   └── modules/        # твои модули
├── alembic/
│   └── env.py
├── scripts/cli/
│   └── commands/       # твои CLI-команды
├── run.py
├── Makefile
├── req.txt
└── .env
```

## Использование в проекте

### Settings

```python
# app/core/settings.py
from bc_fastapi.core.settings import CoreSettings

class AppSettings(CoreSettings):
    product: str = "my-project"
    project_name: str = "My Project"
    my_custom_field: str = ""
```

### Main

```python
# app/main.py
from app.core.settings import AppSettings
from bc_fastapi.core.settings import init_settings, get_settings

init_settings(AppSettings)

from bc_fastapi.main import init_core_bc

app = init_core_bc(
    settings=get_settings(),
    g_router_prefix="/api"
)
```

### Extra lifespan

```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def my_lifespan(app):
    # startup
    yield
    # shutdown

app = init_core_bc(settings=get_settings(), extra_lifespan=my_lifespan)
```

### Создание модуля

```bash
make commands create-module
# Генерирует app/modules/my_module/ с router, service, repo, models, dto, permissions
```

### Роутер

```python
from bc_fastapi.api import BCApiRouter

router = BCApiRouter(prefix="/orders", tags=["Orders"])

@router.get("/")
async def list_orders():
    ...
```

### Модели

```python
from bc_fastapi.core.database import Base
from bc_fastapi.core.database.mixins import UUIDMixin, TimestampMixin, SoftDeleteMixin

class Order(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "orders"
```

### CRUD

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
```

## JWT / OAuth — режимы работы

### Режим 1 — выпуск и проверка токенов (identity-сервис)

```env
OAUTH__PUBLIC_KEY="-----BEGIN PUBLIC KEY-----
<key>
-----END PUBLIC KEY-----"

OAUTH__PRIVATE_KEY="-----BEGIN PRIVATE KEY-----
<key>
-----END PRIVATE KEY-----"
```

Генерация ключей ES256:
```bash
openssl ecparam -name prime256v1 -genkey -noout | openssl pkcs8 -topk8 -nocrypt > private.pem
openssl ec -in private.pem -pubout > public.pem
```

Identity-сервис публикует публичный ключ через:
```
GET /.well-known/jwks.json
```

### Режим 2 — только проверка токенов (все остальные сервисы)

```env
OAUTH__JWKS_URL=https://id.example.com/.well-known/jwks.json
```

При старте подтягивает ключ с указанного URL и кэширует его.
При ротации ключа обновляет автоматически (lazy refresh, кулдаун 5 минут).

## Обновление bc_fastapi

```bash
cd bc_fastapi && git pull
```

## Требования

- Python 3.11+
- PostgreSQL
- Зависимости в `bc_fastapi/req.txt`
