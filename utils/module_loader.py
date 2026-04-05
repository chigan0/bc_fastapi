import importlib
import warnings
from pathlib import Path
from types import ModuleType
from typing import Iterator

# Сначала bc_fastapi, потом app (и другие)
_modules_paths: list[tuple[Path, str]] = [
    (Path(__file__).resolve().parent.parent / "modules", "bc_fastapi.modules"),
]


def register_modules_path(path: Path, package_prefix: str) -> None:
    """Регистрирует папку модулей для autodiscover.

    Пример:
        register_modules_path(Path("app/modules"), "app.modules")
    """
    _modules_paths.append((path.resolve(), package_prefix))


def iter_submodules(submodule: str) -> Iterator[ModuleType]:
    """
    Обходит все зарегистрированные папки модулей.
    Сначала bc_fastapi/modules/, потом app/modules/ (и другие).
    """
    for modules_path, package_prefix in _modules_paths:
        if not modules_path.exists():
            continue

        for module_dir in sorted(modules_path.iterdir()):
            if not module_dir.is_dir() or module_dir.name.startswith("_"):
                continue

            module_name = module_dir.name
            as_file = module_dir / f"{submodule}.py"
            as_pkg  = module_dir / submodule / "__init__.py"
            as_dir  = module_dir / submodule

            if as_dir.is_dir() and not as_pkg.exists():
                print(
                    module_name,
                    module_dir,
                    as_file,
                    as_pkg,
                    as_dir
                )

                warnings.warn(
                    f"[module_loader] Module '{module_name}': '{submodule}/' found "
                    f"but missing __init__.py — skipped.",
                    stacklevel=2,
                )
                continue

            if not as_file.exists() and not as_pkg.exists():
                continue

            yield importlib.import_module(f"{package_prefix}.{module_name}.{submodule}")
