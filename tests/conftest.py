import pytest
from unittest.mock import MagicMock

from bc_fastapi.common.logger import base as logger_base
from bc_fastapi.core.settings import get_settings


@pytest.fixture(autouse=True)
def reset_logger_state():
    """Сбрасывает глобальный реестр и _initialized у всех классов между тестами."""
    original_registry = logger_base._LOGGER_REGISTRY.copy()
    yield
    for cls in logger_base._LOGGER_REGISTRY:
        cls._initialized = False
        cls._logger = None
        cls.log = None
    logger_base._LOGGER_REGISTRY.clear()
    logger_base._LOGGER_REGISTRY.extend(original_registry)
    for cls in original_registry:
        cls._initialized = False
        cls._logger = None


@pytest.fixture(autouse=True)
def mock_settings(monkeypatch, tmp_path):
    """Подменяет get_settings(), чтобы logger писал во временную директорию."""
    fake = MagicMock()
    fake.logger_base_path = tmp_path / "logs"
    monkeypatch.setattr(logger_base, "get_settings", lambda: fake)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
