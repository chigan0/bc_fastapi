from typing import Set, Optional, List, Dict, Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from bc_fastapi.core.settings import get_settings
from bc_fastapi.core.debug import debug_print

settings = get_settings()
db_settings = settings.db

engine = create_async_engine(
    db_settings.url,
    echo=db_settings.echo,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=5,
    pool_recycle=3600,
)

async_session_factory = async_sessionmaker(engine, expire_on_commit=False)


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


@event.listens_for(engine.sync_engine, "connect")
def set_timezone(dbapi_connection, _):
    cursor = dbapi_connection.cursor()
    
    try:
        db_type = engine.dialect.name
        timezone = "+05:00"

        if db_type == "postgresql":
            cursor.execute(f"SET TIME ZONE '{timezone}'")
    
        elif db_type == "mysql":
            cursor.execute(f"SET time_zone = '{timezone}'")
            
        else:
            return
    except Exception as e:
        debug_print(str(e), label="DB TIMEZONE WARNING")

    finally:
        cursor.close()
