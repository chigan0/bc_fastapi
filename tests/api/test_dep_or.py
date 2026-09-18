import pytest
from fastapi import Depends, Header, HTTPException

from bc_fastapi.api.deps import dep_or


class TestDepOr:
	async def test_returns_first_successful_dependency(self, make_request):
		async def first(x_a: str | None = Header(default=None)):
			if x_a is None:
				raise HTTPException(401, "no a")
			return f"first:{x_a}"

		async def second(x_b: str | None = Header(default=None)):
			return f"second:{x_b}"

		combined = dep_or(first, second)
		result = await combined(make_request({"x-a": "hello"}))
		assert result == "first:hello"

	async def test_falls_back_to_second_when_first_raises(self, make_request):
		async def first(x_a: str | None = Header(default=None)):
			raise HTTPException(401, "always fails")

		async def second(x_b: str | None = Header(default=None)):
			return f"second:{x_b}"

		combined = dep_or(first, second)
		result = await combined(make_request({"x-b": "world"}))
		assert result == "second:world"

	async def test_raises_last_exception_when_all_fail(self, make_request):
		async def first():
			raise HTTPException(401, "first failed")

		async def second():
			raise HTTPException(403, "second failed")

		combined = dep_or(first, second)

		with pytest.raises(HTTPException) as exc:
			await combined(make_request())

		assert exc.value.status_code == 403
		assert exc.value.detail == "second failed"

	async def test_missing_required_param_counts_as_failure_and_tries_next(
		self, make_request
	):
		# x_required без default — FastAPI кладёт это в solved.errors (422-валидация),
		# а не роняет функцию исключением. Отдельная от "except Exception" ветка в dep_or.
		async def first(x_required: str = Header()):
			return f"first:{x_required}"

		async def second(x_b: str | None = Header(default=None)):
			return f"second:{x_b}"

		combined = dep_or(first, second)
		result = await combined(
			make_request({"x-b": "fallback"})
		)  # x-required отсутствует
		assert result == "second:fallback"

	async def test_sync_dependency_result_returned_without_double_await(
		self, make_request
	):
		def first(x_a: str | None = Header(default=None)):
			return f"sync:{x_a}"

		combined = dep_or(first)
		result = await combined(make_request({"x-a": "value"}))
		assert result == "sync:value"

	async def test_accepts_depends_wrapped_callables(self, make_request):
		def provider(x_a: str | None = Header(default=None)):
			return f"wrapped:{x_a}"

		combined = dep_or(Depends(provider))
		result = await combined(make_request({"x-a": "value"}))
		assert result == "wrapped:value"

	async def test_single_dependency_success(self, make_request):
		async def only(x_a: str | None = Header(default=None)):
			return f"only:{x_a}"

		combined = dep_or(only)
		result = await combined(make_request({"x-a": "value"}))
		assert result == "only:value"
