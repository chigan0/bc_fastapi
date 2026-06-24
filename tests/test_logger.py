import logging
import asyncio
from queue import Queue
from logging.handlers import QueueHandler
from pathlib import Path

import pytest

from bc_fastapi.common.logger.context import (
    SessionContext,
    SessionFilter,
    get_session_id,
    set_session_id,
    reset_session_id,
)
from bc_fastapi.common.logger.handlers import SessionAwareHandler
from bc_fastapi.common.logger.base import BaseLogger, LoggerSettings
from bc_fastapi.common.logger.manager import LoggerManager


# ──────────────────────────── SessionContext ────────────────────────────────

class TestSessionContext:
    def test_set_and_get(self):
        token = set_session_id("abc-123")
        assert get_session_id() == "abc-123"
        reset_session_id(token)
        assert get_session_id() is None

    def test_context_manager_sync(self):
        assert get_session_id() is None
        with SessionContext("sess-1"):
            assert get_session_id() == "sess-1"
        assert get_session_id() is None

    async def test_context_manager_async(self):
        assert get_session_id() is None
        async with SessionContext("sess-async"):
            assert get_session_id() == "sess-async"
        assert get_session_id() is None

    def test_nested_contexts(self):
        with SessionContext("outer"):
            assert get_session_id() == "outer"
            with SessionContext("inner"):
                assert get_session_id() == "inner"
            assert get_session_id() == "outer"
        assert get_session_id() is None


# ──────────────────────────── SessionFilter ─────────────────────────────────

class TestSessionFilter:
    def test_adds_session_id_to_record(self):
        f = SessionFilter()
        record = logging.LogRecord("test", logging.INFO, "", 0, "msg", (), None)

        with SessionContext("filter-sess"):
            f.filter(record)

        assert record.session_id == "filter-sess"

    def test_adds_none_when_no_session(self):
        f = SessionFilter()
        record = logging.LogRecord("test", logging.INFO, "", 0, "msg", (), None)
        f.filter(record)
        assert record.session_id is None


# ──────────────────────────── SessionAwareHandler ───────────────────────────

class TestSessionAwareHandler:
    def test_writes_to_default_file_without_session(self, tmp_path):
        handler = SessionAwareHandler(base_path=tmp_path, file_name="app")
        handler.setFormatter(logging.Formatter("%(message)s"))

        record = logging.LogRecord("test", logging.INFO, "", 0, "hello", (), None)
        record.session_id = None
        handler.emit(record)
        handler.close()

        log_file = tmp_path / "app.log"
        assert log_file.exists()
        assert "hello" in log_file.read_text()

    def test_writes_to_session_file_with_session(self, tmp_path):
        handler = SessionAwareHandler(base_path=tmp_path, file_name="app")
        handler.setFormatter(logging.Formatter("%(message)s"))

        record = logging.LogRecord("test", logging.INFO, "", 0, "session-msg", (), None)
        record.session_id = "sess-xyz"
        handler.emit(record)
        handler.close()

        session_file = tmp_path / "sess-xyz" / "app.log"
        assert session_file.exists()
        assert "session-msg" in session_file.read_text()

    def test_different_sessions_go_to_different_files(self, tmp_path):
        handler = SessionAwareHandler(base_path=tmp_path, file_name="app")
        handler.setFormatter(logging.Formatter("%(message)s"))

        for sid in ("s1", "s2"):
            r = logging.LogRecord("test", logging.INFO, "", 0, f"msg-{sid}", (), None)
            r.session_id = sid
            handler.emit(r)

        handler.close()

        assert (tmp_path / "s1" / "app.log").read_text().strip() == "msg-s1"
        assert (tmp_path / "s2" / "app.log").read_text().strip() == "msg-s2"


# ──────────────────────────── BaseLogger ────────────────────────────────────

class TestBaseLogger:
    def _make_logger_cls(self, tmp_path: Path, name: str = "test_log"):
        class MyLogger(BaseLogger):
            logger_settings = LoggerSettings(file_name=name)
        return MyLogger

    def test_subclass_registered(self, tmp_path):
        from bc_fastapi.common.logger.base import _LOGGER_REGISTRY
        cls = self._make_logger_cls(tmp_path)
        assert cls in _LOGGER_REGISTRY

    def test_init_logger(self, tmp_path):
        cls = self._make_logger_cls(tmp_path)
        queue = Queue()
        qh = QueueHandler(queue)
        cls.init_logger(qh)

        assert cls.is_initialized()
        assert cls._logger is not None

    def test_init_logger_idempotent(self, tmp_path):
        cls = self._make_logger_cls(tmp_path)
        queue = Queue()
        qh = QueueHandler(queue)

        cls.init_logger(qh)
        cls.init_logger(qh)  # второй вызов — ничего не ломает

        assert cls.is_initialized()

    def test_trace_sync(self, tmp_path):
        cls = self._make_logger_cls(tmp_path)
        queue = Queue()
        qh = QueueHandler(queue)
        cls.init_logger(qh)

        calls = []

        @cls.trace(name="do_work")
        def do_work(x):
            calls.append(x)
            return x * 2

        result = do_work(5)
        assert result == 10
        assert calls == [5]

    async def test_trace_async(self, tmp_path):
        cls = self._make_logger_cls(tmp_path)
        queue = Queue()
        qh = QueueHandler(queue)
        cls.init_logger(qh)

        calls = []

        @cls.trace(name="async_work")
        async def async_work(x):
            await asyncio.sleep(0)
            calls.append(x)
            return x + 1

        result = await async_work(3)
        assert result == 4
        assert calls == [3]

    def test_missing_logger_settings_raises(self):
        with pytest.raises(TypeError):
            class BrokenLogger(BaseLogger):
                pass  # нет logger_settings


# ──────────────────────────── LoggerManager ─────────────────────────────────

class TestLoggerManager:
    def test_init_all_and_stop(self, tmp_path):
        class AppLogger(BaseLogger):
            logger_settings = LoggerSettings(file_name="app")

        LoggerManager._initialized = False
        LoggerManager._global_listener = None

        LoggerManager.init_all()
        assert LoggerManager._initialized
        assert LoggerManager._global_listener is not None

        LoggerManager.stop_all()
        LoggerManager._initialized = False
        LoggerManager._global_listener = None

    def test_init_all_idempotent(self, tmp_path):
        class AppLogger2(BaseLogger):
            logger_settings = LoggerSettings(file_name="app2")

        LoggerManager._initialized = False
        LoggerManager._global_listener = None

        LoggerManager.init_all()
        LoggerManager.init_all()  # второй вызов

        assert LoggerManager._initialized
        LoggerManager.stop_all()
        LoggerManager._initialized = False
        LoggerManager._global_listener = None
