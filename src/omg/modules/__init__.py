"""Command discovery and dispatch.

Core commands live in the `omg.commands` package. Custom commands are plain python
files exposing an `entrypoint(argv)` function, loaded by file path (never through
sys.path, so their names can not shadow other modules) from:
    - $OMG_HOME/plugins/*.py   (recommended)
    - omg/modules/*.py         (legacy location)
Core commands take precedence over custom ones with the same name.
"""
import glob
import importlib
import importlib.util
import os
import pkgutil
import sys
from types import ModuleType
from typing import Dict, List

import omg.commands
import omg.core.exceptions as exceptions
from omg.core.paths import plugins_dir

_LEGACY_DIR = os.path.dirname(__file__)


def _core_commands() -> List[str]:
    return sorted(info.name for info in pkgutil.iter_modules(omg.commands.__path__) if not info.name.startswith("_"))


def _custom_commands() -> Dict[str, str]:
    commands = {}
    for directory in (_LEGACY_DIR, plugins_dir()):
        for path in sorted(glob.glob(os.path.join(directory, "*.py"))):
            name = os.path.basename(path)[:-3]
            if not name.startswith("_"):
                commands[name] = path
    return commands


def list_modules() -> List[str]:
    """Names of every available command (core first, then custom ones)."""
    core = _core_commands()
    return core + sorted(name for name in _custom_commands() if name not in core)


def load_module(module_name: str) -> ModuleType:
    if module_name in _core_commands():
        return importlib.import_module(f"omg.commands.{module_name}")
    path = _custom_commands().get(module_name)
    if path is None:
        raise exceptions.ModuleNotFoundException(module_name)
    qualified = f"omg_plugins.{module_name}"
    if qualified in sys.modules:
        return sys.modules[qualified]
    spec = importlib.util.spec_from_file_location(qualified, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[qualified] = module
    spec.loader.exec_module(module)
    return module


def call_module(module_name: str, argv: List[str]) -> None:
    """Run a command with its arguments."""
    module = load_module(module_name)
    entrypoint = getattr(module, "entrypoint", None)
    if entrypoint is None:
        raise exceptions.ModuleEntryPointNotFoundException(module_name)
    entrypoint(argv)
