import pytest

import bc_fastapi.api.di as di_module


class _FakeSession:
	def __init__(self):
		self.rollback_called = False

	async def rollback(self):
		self.rollback_called = True


class _FakeSessionFactory:
	"""Подмена async_session_factory — `async with async_session_factory() as session`."""

	def __init__(self, session):
		self._session = session

	def __call__(self):
		return self

	async def __aenter__(self):
		return self._session

	async def __aexit__(self, exc_type, exc, tb):
		return False


class TestGetDbSession:
	async def test_yields_session_and_no_rollback_on_success(self, monkeypatch):
		session = _FakeSession()
		monkeypatch.setattr(
			di_module, "async_session_factory", _FakeSessionFactory(session)
		)

		gen = di_module.get_db_session()
		yielded = await gen.__anext__()
		assert yielded is session

		with pytest.raises(StopAsyncIteration):
			await gen.__anext__()

		assert session.rollback_called is False

	async def test_rolls_back_and_reraises_on_exception(self, monkeypatch):
		session = _FakeSession()
		monkeypatch.setattr(
			di_module, "async_session_factory", _FakeSessionFactory(session)
		)

		gen = di_module.get_db_session()
		await gen.__anext__()

		with pytest.raises(ValueError, match="boom"):
			await gen.athrow(ValueError("boom"))

		assert session.rollback_called is True
