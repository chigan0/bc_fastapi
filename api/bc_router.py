from __future__ import annotations

import warnings
from fastapi import APIRouter

_REGISTRY: list[BCRouter] = []


class BCRouter(APIRouter):
	def __init__(
		self,
		*args,
		version: str | None = None,
		name: str | None = None,
		**kwargs,
	):
		if version is not None:
			existing = kwargs.pop("prefix", "")
			kwargs["prefix"] = f"/{version}{existing}"

		super().__init__(*args, **kwargs)

		self.version = version
		self.name = name
		self._primary_api_routers: dict[str, object] = {}

		_REGISTRY.append(self)

	def include_router(self, router, *, prefix: str = "", **kwargs):
		from bc_fastapi.api.bc_api_router import BCApiRouter

		if isinstance(router, BCApiRouter):
			full_prefix = (prefix or "") + (router.prefix or "")

			if full_prefix in self._primary_api_routers:
				primary = self._primary_api_routers[full_prefix]
				paths_merged = []

				for path, method_schemas in router._schema_map.items():
					if path in primary._schema_map:
						for method, schema in method_schemas.items():
							if method in primary._schema_map[path]:
								warnings.warn(
									f"OPTIONS schema conflict: {method} {full_prefix}{path} — "
									f"schema will be overwritten by the second router",
									stacklevel=2,
								)
							primary._schema_map[path][method] = schema
						paths_merged.append(path)

				# Remove duplicate OPTIONS routes for merged paths
				if paths_merged:
					router.routes = [
						r for r in router.routes
						if not (
							getattr(r, "path", None) in paths_merged
							and "OPTIONS" in getattr(r, "methods", set())
						)
					]
			else:
				self._primary_api_routers[full_prefix] = router

		super().include_router(router, prefix=prefix, **kwargs)


def get_registered_routers() -> list[BCRouter]:
	return list(_REGISTRY)


def clear_registry() -> None:
	_REGISTRY.clear()
