from bc_fastapi.core.debug import debug_print
from bc_fastapi.utils.module_loader import iter_submodules


def load_all_models() -> None:
    loaded = [f"  + {mod.__name__}" for mod in iter_submodules("models")]

    if loaded:
        debug_print("\n".join(loaded), label="all_models: загружены модели")
