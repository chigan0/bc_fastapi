import importlib, pkgutil
from pathlib import Path

_package_path = Path(__file__).resolve().parent


for module_info in pkgutil.iter_modules([str(_package_path)]):
	_, module_name, is_pkg = module_info
	importlib.import_module(f"{__package__}.{module_name}")
