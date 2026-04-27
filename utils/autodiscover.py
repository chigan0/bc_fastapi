from bc_fastapi.api.bc_router import BCRouter, get_registered_routers
from bc_fastapi.core.debug import debug_print
from bc_fastapi.utils.module_loader import iter_submodules


def autodiscover_routers() -> list[BCRouter]:
    for mod in iter_submodules("router"):
        parent = mod.__name__.rsplit(".", 1)[0]
        parent_mod = __import__(parent, fromlist=["__core_module__"])

        if getattr(parent_mod, "__core_module__", False):
            continue

    routers = get_registered_routers()

    if routers:
        lines = [
            f"  + {r.name or '?'} version={r.version!r} prefix={r.prefix!r}"
            for r in routers
        ]
        debug_print("\n".join(lines), label="autodiscover: загружены роутеры")

    return routers
