import warnings

from fastapi import APIRouter

from bc_fastapi.core.debug import debug_print
from bc_fastapi.utils.module_loader import iter_submodules


def autodiscover_routers() -> list[APIRouter]:
    """
    Scan app/modules/*/router(.py|/__init__.py), import each,
    and collect the 'module_router' attribute.

    Convention: every module that wants to be auto-registered
    must expose a single  module_router = APIRouter(...)  in its router file.
    """
    routers = []
    loaded  = []

    for mod in iter_submodules("router"):
        # Skip core modules — they don't expose API routes
        parent = mod.__name__.rsplit(".", 1)[0]
        parent_mod = __import__(parent, fromlist=["__core_module__"])

        if getattr(parent_mod, "__core_module__", False):
            continue

        module_router = getattr(mod, "module_router", None)

        if module_router is None:
            warnings.warn(
                f"[autodiscover] {mod.__name__}: no 'module_router' — skipped. "
                f"Add  module_router = APIRouter()  to the router file.",
                stacklevel=2,
            )
            continue

        routers.append(module_router)
        loaded.append(f"  + {mod.__name__}")

    if loaded:
        debug_print("\n".join(loaded), label="autodiscover: загружены роутеры")

    return routers
