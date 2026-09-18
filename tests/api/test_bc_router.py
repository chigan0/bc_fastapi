from bc_fastapi.api.bc_router import BCRouter, get_registered_routers, clear_registry

# reset_bc_router_registry (autouse) — в tests/api/conftest.py


class TestVersionPrefix:
	def test_no_version_leaves_prefix_untouched(self):
		router = BCRouter(prefix="/custom")
		assert router.prefix == "/custom"
		assert router.version is None

	def test_no_version_no_prefix(self):
		router = BCRouter()
		assert router.prefix == ""
		assert router.version is None

	def test_version_without_existing_prefix(self):
		router = BCRouter(version="v1")
		assert router.prefix == "/v1"
		assert router.version == "v1"

	def test_version_combines_with_existing_prefix(self):
		router = BCRouter(version="v1", prefix="/auth")
		assert router.prefix == "/v1/auth"

	def test_name_is_stored(self):
		router = BCRouter(name="auth")
		assert router.name == "auth"

	def test_name_defaults_to_none(self):
		router = BCRouter()
		assert router.name is None


class TestRegistry:
	def test_creating_router_registers_it(self):
		clear_registry()
		router = BCRouter()
		assert router in get_registered_routers()

	def test_get_registered_routers_returns_a_copy(self):
		clear_registry()
		BCRouter()
		routers = get_registered_routers()
		routers.append("not-a-router")
		assert "not-a-router" not in get_registered_routers()

	def test_clear_registry_empties_it(self):
		BCRouter()
		assert get_registered_routers()
		clear_registry()
		assert get_registered_routers() == []

	def test_multiple_routers_all_registered_in_order(self):
		clear_registry()
		first = BCRouter(name="a")
		second = BCRouter(name="b")
		assert get_registered_routers() == [first, second]
