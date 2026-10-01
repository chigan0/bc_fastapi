import pytest
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from bc_fastapi.core.settings import DatabaseConfig

from .helpers import TestBase


class _DbEnv(BaseSettings):
	"""Те же DB__* из .env, что и у приложения — без инициализации самого приложения."""

	model_config = SettingsConfigDict(env_file=".env", env_nested_delimiter="__", extra="ignore")
	db: DatabaseConfig | None = None


@pytest.fixture(scope="session")
def db_url() -> str:
	config = _DbEnv().db
	if config is None:
		pytest.skip("DB__* is not configured")
	return config.url


async def _run_on_fresh_engine(url: str, fn) -> None:
	engine = create_async_engine(url, poolclass=NullPool)
	try:
		async with engine.begin() as conn:
			await conn.run_sync(fn)
	finally:
		await engine.dispose()


@pytest.fixture(scope="session")
async def db_tables(db_url):
	"""Таблицы bcf_test_* на весь прогон. Свой движок на каждый шаг: у
	тестов библиотеки loop может быть свой на каждый тест (pyproject
	bc_fastapi), а asyncpg-соединение живёт в одном loop."""
	await _run_on_fresh_engine(db_url, TestBase.metadata.drop_all)
	await _run_on_fresh_engine(db_url, TestBase.metadata.create_all)
	yield
	await _run_on_fresh_engine(db_url, TestBase.metadata.drop_all)


@pytest.fixture
async def session_factory(db_url, db_tables) -> async_sessionmaker[AsyncSession]:
	engine = create_async_engine(db_url, poolclass=NullPool)

	# Каждый тест — с пустых таблиц.
	async with engine.begin() as conn:
		for table in reversed(TestBase.metadata.sorted_tables):
			await conn.execute(table.delete())

	yield async_sessionmaker(engine, expire_on_commit=False)
	await engine.dispose()


@pytest.fixture
async def session(session_factory):
	async with session_factory() as session:
		yield session
