from typing import Set, Optional, List, Dict, Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncEngine, AsyncSession
from sqlalchemy.orm import DeclarativeBase

from bc_fastapi.core.settings import get_settings
from bc_fastapi.core.debug import debug_print


engine: Optional[AsyncEngine] = None


class _SessionFactory:
    def __init__(self):
        self._factory: Optional[async_sessionmaker] = None

    def __call__(self) -> AsyncSession:
        if self._factory is None:
            raise RuntimeError("Database is not initialized. Set DB__* env vars.")
        return self._factory()


async_session_factory = _SessionFactory()


class Base(DeclarativeBase):
    def to_dict(
        self,
        include: Optional[List[str]] = None,
        exclude: Optional[List[str]] = None,
        rename: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        if include:
            attrs_to_process: Set[str] = set(include)
        else:
            attrs_to_process: Set[str] = {c.name for c in self.__table__.columns}

        exclude_set: Set[str] = set(exclude) if exclude else set()
        final_attrs: Set[str] = attrs_to_process - exclude_set
        rename_map = rename if rename else {}

        return {rename_map.get(attr, attr): getattr(self, attr) for attr in final_attrs}


def init_database() -> None:
    global engine
    settings = get_settings()

    if settings.db is None:
        return

    engine = create_async_engine(
        settings.db.url,
        echo=settings.db.echo,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=5,
        pool_recycle=3600,
    )
    async_session_factory._factory = async_sessionmaker(engine, expire_on_commit=False)

    event.listen(engine.sync_engine, "connect", _set_timezone)


def _set_timezone(dbapi_connection, _):
    cursor = dbapi_connection.cursor()
    try:
        db_type = engine.dialect.name
        timezone = "+05:00"
        if db_type == "postgresql":
            cursor.execute(f"SET TIME ZONE '{timezone}'")
        elif db_type == "mysql":
            cursor.execute(f"SET time_zone = '{timezone}'")
    except Exception as e:
        debug_print(str(e), label="DB TIMEZONE WARNING")
    finally:
        cursor.close()


async def init_models():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def check_database_connection(auto_raise: bool = True) -> bool:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as e:
        if auto_raise:
            raise
        debug_print(str(e), label="DB CHECK ERROR")
        return False


async def get_real_db_type() -> str:
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT version()"))
            version_info = (await result.fetchone())[0].lower()

            if "postgresql" in version_info:
                return "postgresql"
            if "mysql" in version_info or "mariadb" in version_info:
                return "mysql"
            if "sqlite" in version_info:
                return "sqlite"

    except Exception:
        return engine.dialect.name
