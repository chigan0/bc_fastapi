import importlib, pkgutil
from pathlib import Path

from bc_fastapi.cli.base_command import BaseCommand

__all__ = ("BaseCommand",)
_package_path = Path(__file__).resolve().parent


for module_info in pkgutil.iter_modules([str(_package_path)]):
	_, module_name, is_pkg = module_info

	if module_name == "base_command":
		continue

	importlib.import_module(f"{__package__}.{module_name}")
