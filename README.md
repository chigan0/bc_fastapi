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

Доступные миксины:

| Миксин | Добавляет |
|---|---|
| `UUIDMixin` | `uuid` (UUID4, уникальный) |
| `TimestampMixin` | `created_at`, `updated_at` |
| `SoftDeleteMixin` | `deleted_at`, `is_deleted` |
| `BaseChangeRequestMixin` | `uuid`, `request_type`, `status`, `payload`, `block_hash`, `parent_request_id`, `parent_request_uuid`, `rejection_reason`, `reviewer_uuid`, `reviewed_at`, `created_at` |
| `BaseRequestReviewMixin` | `uuid`, `vote`, `comment`, `created_at` |
| `BaseAuditLogMixin` | `uuid`, `action`, `diff`, `created_at` |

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

### Фильтры

`FilterSet` — декларативный класс-конфигурация фильтров для эндпоинта. Описывает **что** фильтровать, `as_dependency(model)` компилирует это в FastAPI dependency который возвращает список SQLAlchemy WHERE-клауз.

#### Простые фильтры

```python
from bc_fastapi.common.crud import FilterSet, FilterField
from bc_fastapi.common.crud.enums import Lookup

class OrderFilterSet(FilterSet):
    status      = FilterField([Lookup.exact])
    title       = FilterField([Lookup.icontains])
    created_at  = FilterField([Lookup.gte, Lookup.lte])
    client__uuid = FilterField([Lookup.exact])   # traversal через relationship
```

Каждый `FilterField` генерирует query-параметры:

| Объявление | Query-параметр |
|---|---|
| `FilterField([Lookup.exact])` | `?status=PENDING` |
| `FilterField([Lookup.icontains])` | `?title__icontains=foo` |
| `FilterField([Lookup.gte, Lookup.lte])` | `?created_at__gte=...&created_at__lte=...` |
| `FilterField([Lookup.exact])` с `__` | `?client_uuid=...` → `WHERE client.has(uuid == ...)` |

Подключение к эндпоинту:

```python
@router.get("/", response_model=list[OrderListItem])
async def list_orders(
    service: OrderService = Depends(),
    filters: list = Depends(OrderFilterSet.as_dependency(Order)),
):
    return await service.list_orders(filters)
```

#### OR-группы (`BcOrGroup`)

Объединяют несколько полей в один query-параметр через `OR`:

```python
from bc_fastapi.common.crud import FilterSet, FilterField, BcOrGroup
from bc_fastapi.common.crud.enums import Lookup

class OrderFilterSet(FilterSet):
    name_ru = FilterField([Lookup.icontains])
    name_kz = FilterField([Lookup.icontains])
    status  = FilterField([Lookup.exact])

    class Config:
        or_groups = [
            BcOrGroup("search", fields=["name_ru", "name_kz"]),
        ]
```

`?search=ТОО` → `WHERE (name_ru ILIKE '%ТОО%' OR name_kz ILIKE '%ТОО%')`

Поля перечисленные в `BcOrGroup.fields` автоматически исчезают из индивидуальных query-параметров.

`fields` принимает:
- строку `"name_ru"` — lookup берётся из `FilterField.lookups[0]`
- кортеж `("name_ru", Lookup.exact)` — явный lookup

Нормализация и валидация полей происходит один раз при определении класса (`__init_subclass__`), не в рантайме.

### Permissions

```python
from bc_fastapi.common.security.registry import ModulePermissions, auto

class OrderPerms(ModulePermissions, prefix="orders"):
    CREATE = auto()    # "orders:create"
    VIEW = auto()      # "orders:view"
```

Все объявленные права автоматически попадают в `PermissionRegistry` при импорте класса. Используй `PermissionRegistry.get_all()` чтобы получить список всех прав (например, для `seed-perms`).

### Permission dependencies

Классы для защиты эндпоинтов. Все принимают `BcPermRem` или строку.

```python
from bc_fastapi.api.deps import (
    RequirePermission,
    RequireAnyPermission,
    RequireExactOnePermission,
    EnrichPermission,
    BcPermRem,
)
```

**`BcPermRem(permission, **meta)`** — обёртка над строкой права с произвольными метаданными. Когда право совпадает, `meta` сохраняется в `user["meta"]`.

```python
BcPermRem(OrderPerms.REVIEW_LEGAL, role=ReviewRole.LEGAL)
# при совпадении: user["meta"]["role"] == ReviewRole.LEGAL
```

**`RequirePermission`** — пропускает если у пользователя есть **все** перечисленные права.

```python
@router.delete("/{id}", dependencies=[Depends(RequirePermission(OrderPerms.DELETE))])
```

**`RequireAnyPermission`** — пропускает если есть **хотя бы одно** из перечисленных прав. Мета берётся от первого совпавшего.

```python
user = Depends(RequireAnyPermission(
    BcPermRem(OrderPerms.REVIEW_SECURITY, role=ReviewRole.SECURITY),
    BcPermRem(OrderPerms.REVIEW_LEGAL, role=ReviewRole.LEGAL),
))
```

**`RequireExactOnePermission`** — пропускает если совпало **ровно одно** право. Возвращает `400` при конфликте (несколько совпавших), `403` если ни одного. Используй когда роли взаимоисключающие.

```python
_require_reviewer = RequireExactOnePermission(
    BcPermRem(OrderPerms.REVIEW_SECURITY, role=ReviewRole.SECURITY),
    BcPermRem(OrderPerms.REVIEW_ACCOUNTING, role=ReviewRole.ACCOUNTING),
    BcPermRem(OrderPerms.REVIEW_LEGAL, role=ReviewRole.LEGAL),
)

@router.post("/{id}/review")
async def submit_review(user = Depends(_require_reviewer)):
    role = user["meta"]["role"]   # гарантированно одна роль
```

**`EnrichPermission`** — всегда пропускает (только авторизация). Если одно из прав совпало, записывает мета в `user["meta"]`. Используй когда эндпоинт доступен всем, но поведение зависит от роли.

```python
user = Depends(EnrichPermission(
    BcPermRem(OrderPerms.REVIEW_SECURITY, role=ReviewRole.SECURITY),
    BcPermRem(OrderPerms.REVIEW_LEGAL, role=ReviewRole.LEGAL),
))
# ревьюер:       user["meta"]["role"] задан  → показать все заявки
# обычный юзер:  user.get("meta") is None    → показать только свои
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
