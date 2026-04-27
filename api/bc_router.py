from __future__ import annotations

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

        _REGISTRY.append(self)


def get_registered_routers() -> list[BCRouter]:
    return list(_REGISTRY)


def clear_registry() -> None:
    _REGISTRY.clear()
