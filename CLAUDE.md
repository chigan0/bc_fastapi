# bc_fastapi — внутренний фреймворк поверх FastAPI

Это не сторонняя библиотека и не набор утилит — это собственный слой абстракций
(своего рода мини-Django-admin для FastAPI), на котором построены все модули
`app/modules/*`. Расширяя bc_fastapi, следуй уже заложенным паттернам, а не
изобретай новые — модули проекта рассчитывают на единообразие.

## Строительные блоки

- **`core/database/mixins.py`** — `UUIDMixin` (uuid+index+unique), `SoftDeleteMixin`
  (is_deleted/deleted_at), `TimestampMixin` (created_at/updated_at),
  `SlugMixin` (slug+name — стабильный machine-readable идентификатор + отдельное
  человеко-читаемое имя для UI, напр. Permission: `slug="tenant:create"`,
  `name="Создать тенант"`), `DescriptionMixin` (опциональный `description`,
  сознательно отдельно от `SlugMixin` — не всем сущностям с slug/name нужно
  описание, и наоборот), `BaseChangeRequestMixin` / `BaseRequestReviewMixin` —
  база для Maker-Checker системы заявок (см. ниже).
- **`common/security/`** — JWT-аутентификация и права доступа:
  - `manager.py` (`AuthManager`), `core.py` (`JWTHandler`) — выпуск/валидация
    access и refresh токенов (ES256). `access_token_expire`/`refresh_token_expire`
    имеют реальные дефолты (15 мин / 7 дней), не просто `Optional[...] = None`.
  - `registry.py` (`PermissionRegistry`, `PermDef`, `ModulePermissions.auto()`) —
    декларативный каталог прав. `PermDef` — **настоящий `str`-сабкласс** (не
    обёртка только для сравнения): `.split()`, membership в `set[str]`,
    сериализация в Pydantic/JSON работают из коробки. Модуль объявляет права
    через `class XPerms(ModulePermissions, prefix="x"): CREATE = auto(label="...")`.
  - `permissions.py` (`permission_matches`, `granted_permissions`,
    `superuser_permissions`) — wildcard-матчинг (`module:*`), включается флагом
    `PermissionsConfig.wildcard_enabled` (`PERMISSIONS__WILDCARD_ENABLED=true`).
    Суперюзер не хранится как отдельная роль в БД — его права собираются
    динамически при каждой выдаче токена через `superuser_permissions(all_slugs)`.
  - `token_extractor.py`, `jwks.py` — извлечение токена из запроса, JWKS-клиент
    для внешних издателей токенов (напр. MS SSO).
  - `api/deps.py` — `RequirePermission`/`RequireAnyPermission`/
    `RequireExactOnePermission`/`EnrichPermission`/`BcPermRem` — FastAPI-деп
    для проверки прав на роуте, поддерживают wildcard через `permission_matches`.
- **`tests/`** — pytest-suite самого фреймворка (`api/`, `common/security/`,
  `common/rate_limit/`), 100% line+branch coverage на `api/` и большей части
  `common/security/`. `asyncio_mode = auto`,
  `asyncio_default_fixture_loop_scope = session` — обязательно при смешивании
  async-фикстур с прямыми обращениями к БД/Redis. Тесты реальные (настоящие
  EC-ключи, настоящие HTTP-запросы через `httpx.AsyncClient`+`ASGITransport`),
  не поверхностные моки. CI — GitHub Actions (`.github/workflows/`), не
  локальный git hook.
- **`common/base_dto.py`** — `BaseDtoApi` (camelCase alias, `populate_by_name=True`)
  и `BaseDtoApiFOrm` — то же самое + `from_attributes=True`. Используй
  `BaseDtoApiFOrm` для всех *Public/*Detail DTO, читаемых из ORM-объектов.
  Да, `FOrm` — опечатка (странный кейс), она разошлась по всему проекту.
  **Не "исправляй" её** — переименование сломает импорты во всех модулях.
- **`common/fields.py` (`bc_field`)** — обёртка над `Field()`, добавляет
  `label` (для фронта) и метаданные для авто-генерации UI:
  - `source`/`value_field`/`label_field` — превращает поле в async-select,
    подгружающий опции с `GET {source}` (например `source="/banks/"`)
  - `choices` — превращает поле в select с фиксированными вариантами
    (`LabeledEnum` или список `{"value":..., "label":...}`)
- **`common/crud/router.py` (`CrudRouter` + `RouteConfig`)** — генерик CRUD-роутер.
  Задаёшь `service_class`/`response_schema`/`create_schema`/`update_schema` и
  включаешь/выключаешь `list_config`/`get_config`/`create_config`/`update_config`/
  `delete_config` — получаешь полный набор REST-ручек без единой строчки
  контроллера. Используется для всех справочников (Kbe/Krp/Kato/Oked/Bank/...).
- **`common/crud/filterset.py` (`FilterSet` + `FilterField`)** — декларативные
  фильтры. `choices=` → авто `widget="select"`, `source=` → `"async-select"`,
  range-lookups → `"range"`. `BcOrGroup` объединяет несколько полей в один
  OR-параметр (например единый `search` по `name_ru`/`name_kz`/`bin_iin`).
- **`common/base_repository.py` (`BaseRepository`)** — генерик-репозиторий:
  `find_all`, `get_by`, `create`, `update`, `count`, `exists_by`, поддержка
  `options=[joinedload(...)]`. Все репозитории проекта наследуются от него.
- **`common/crud/service.py` (`BaseCrudService`)** — генерик-сервис, который
  `CrudRouter` дёргает под капотом. Ловит `IntegrityError` → 409.
- **`cli/base_command.py` (`BaseCommand`)** — команды для `scripts/cli/run.py`.
  Файл в `scripts/cli/commands/*.py` с классом-наследником `BaseCommand`
  подхватывается автоматически (`pkgutil.iter_modules`) — регистрировать
  руками не нужно. Обязательные property: `name`, `description`, `command`,
  метод `run_command()`. Запуск: `make commands ARGS=<command>`.
- **`app/modules/reviews/`** (использует миксины bc_fastapi, но живёт в app) —
  Maker-Checker система заявок с блокчейн-подобной цепочкой (`block_hash`,
  `parent_request_id`). `EntityReviewConfig` — registry на модуль
  (`register(EntityType.X, EntityReviewConfig(apply_create=..., apply_update=...,
  apply_patch=..., required_roles={...}, ...))`. `ChangeRequestType`:
  `CREATE`/`UPDATE`/`PATCH`/`DELETE` — хранится как строка (`native_enum=False`),
  добавление нового значения enum не требует миграции.

## Паттерны при расширении

- **Новый справочник** = 5 файлов: `models/x.py` (модель с `UUIDMixin`+
  `SoftDeleteMixin`+`TimestampMixin`), `dto/api/x.py` (`XBase`→`XCreate`/
  `XUpdate`/`XPublic`), `services/x.py` (`XService(BaseCrudService[...])`),
  `repo.py` (добавить `XRepository(BaseRepository)`), `router.py`
  (`XRouter(CrudRouter)` + `module_router.include_router(XRouter().build())`).
  Копируй структуру `Kbe`/`Bank` — они самые чистые примеры.
- **FK-поле со связью на справочник** — `bc_field(source="/x/",
  value_field="uuid", label_field="name", label="...")`. Это только метаданные
  для фронта; резолв `uuid → id` на бэкенде нужно писать руками (см.
  `app/modules/counterparties/services/apply.py::_resolve_bank_accounts` и
  `repo.py::BankRepository.map_uuids_to_ids`).
- **CLI-команда для разовой миграции данных** — файл в `scripts/cli/commands/`,
  `BaseCommand`, проверяет реальное состояние БД перед изменением
  (не гадай на глаз — грепни/заквери реальные данные, они почти всегда грязнее,
  чем кажется). После того как отработала и локально, и на всех окружениях —
  удаляй файл, это одноразовый скрипт, а не постоянная утилита.
- **Расширение review-флоу** (например второй тип операции для сущности) —
  добавляй хук в `BaseEntityRequestService` (`_validate_create`/
  `_validate_update`/`_validate_patch`) и/или новый `apply_*` в
  `EntityReviewConfig`, а не пиши отдельную parallel-систему. `_paginate`/
  dispatch по `request_type` в `reviews/services.py` уже общий на все сущности.

## Известные грабли

- **`bc_field(...)` не проставляет `default=None` автоматически**, даже если
  тип поля `Optional[X]`. Без явного `default=None` pydantic всё равно считает
  поле обязательным — ломает partial-update (`CounterpartiesUpdate` и т.п.),
  причём тихо, без явной ошибки в схеме. Всегда указывай `default=None` явно
  для опциональных полей в `*Update`-схемах.
- **`alembic revision --autogenerate` цепляет несвязанные модули**, если они
  импортированы (например `app/modules/qr/` — незакоммиченная работа другого
  разработчика). Всегда читай сгенерированный файл целиком перед
  `alembic upgrade` и вычищай лишнее (`op.create_table`/`drop_table`/
  `create_index` для того, что не относится к твоей задаче).
- **Nested git repo**: `bc_fastapi/` — отдельный git-репозиторий внутри
  основного (не submodule в `.gitmodules`, а gitlink). Не трогай его git-состояние
  (status/commit/push) из основного репо без явного запроса пользователя.
- **`has_pending_for_entity`** (`app/modules/reviews/repo.py`) блокирует
  создание новой заявки, если по сущности уже есть PENDING **любого** типа
  (не только UPDATE) — так и должно быть. Раньше там был лишний фильтр
  `request_type == UPDATE`, из-за которого параллельные PATCH-заявки не
  ловились вообще — если увидишь похожий фильтр по конкретному типу в такой
  проверке, это почти наверняка та же ошибка.
- **Не заворачивай permission-строки в кастующие обёртки** (`str(x)` на входе
  в сравнение и т.п.) — это костыль поверх симптома. Если что-то не матчится
  как `str` (например, кастомный тип permission не работает с `.split()` или
  membership в `set[str]`), делай его настоящим `str`-сабклассом (см. `PermDef`
  в `registry.py`) — так это работает со всем стандартным `str`-API сразу,
  без точечных касто́в по всему коду.
- **`SlugMixin.slug` — `unique=True`, `NOT NULL`, без `server_default`.**
  Добавление миксина к уже населённой таблице через `alembic upgrade` упадёт,
  если в таблице есть строки — миграция сработает только на пустой таблице
  (или с ручным backfill/`server_default` в самой миграции). Перед
  `alembic upgrade head` после добавления `SlugMixin`/`DescriptionMixin`
  проверь, пуста ли целевая таблица на всех окружениях, куда планируешь катить.
- **`bc_fastapi/tests/` пишутся с `leeway=8`** при проверке подписи JWT в
  тестах (`pyjwt.decode(..., leeway=8)`) — тот же дефолт, что у
  `JWTHandler.decode()` в проде. `unix_time()` округляет `iat` через `round()`,
  и без leeway декодирование сразу после выпуска токена может упасть с
  `ImmatureSignatureError`. Не подбирай случайное число (`leeway=1` и т.п.) —
  используй ровно прод-дефолт.
- **Мокая `httpx.AsyncClient` в тестах** (например для JWKS-клиента) —
  сохраняй оригинал (`_real = httpx.AsyncClient`) до `monkeypatch.setattr`,
  иначе замена внутри себя же вызывает `httpx.AsyncClient(...)` и уходит в
  `RecursionError`, потому что патчится сам разделяемый модуль `httpx`, а не
  локальная ссылка.
