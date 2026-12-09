"""Command catalog: discovery and dispatch.

Sources, by priority (a name is only taken once):
    1. core commands: modules of the `omg.commands` package exposing COMMAND
    2. installed plugins: entry points of the group "omg.commands"
       (a Command subclass, a Command instance, or a module with COMMAND/entrypoint)
    3. plugin files: $OMG_HOME/plugins/*.py, then omg/modules/*.py (legacy location),
       loaded by file path (never through sys.path)

A plugin file can either expose `COMMAND = MyCommand()` (see omg.core.command) or the
historical `entrypoint(argv)` function.
"""
import glob
import importlib
import importlib.util
import inspect
import os
import pkgutil
import sys
from importlib.metadata import entry_points
from types import ModuleType
from typing import Dict, List, Optional

import omg.commands
import omg.core.exceptions as exceptions
from omg.core.command import Command, ModuleCommand
from omg.core.paths import plugins_dir

_LEGACY_DIR = os.path.dirname(__file__)
_CATALOG: Optional[Dict[str, Command]] = None
_ALIASES: Dict[str, str] = {}


def _as_command(name: str, obj) -> Optional[Command]:
    if isinstance(obj, Command):
        return obj
    if inspect.isclass(obj) and issubclass(obj, Command):
        return obj()
    if isinstance(obj, ModuleType):
        if isinstance(getattr(obj, "COMMAND", None), Command):
            return obj.COMMAND
        if callable(getattr(obj, "entrypoint", None)):
            return ModuleCommand(name, obj)
    return None


def _load_file(name: str, path: str) -> ModuleType:
    qualified = f"omg_plugins.{name}"
    spec = importlib.util.spec_from_file_location(qualified, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[qualified] = module
    spec.loader.exec_module(module)
    return module


def _plugin_entry_points():
    try:
        return list(entry_points(group="omg.commands"))
    except Exception:
        return []


def catalog() -> Dict[str, Command]:
    global _CATALOG
    if _CATALOG is not None:
        return _CATALOG
    commands: Dict[str, Command] = {}
    _ALIASES.clear()

    for info in pkgutil.iter_modules(omg.commands.__path__):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"omg.commands.{info.name}")
        command = _as_command(info.name, module)
        if command:
            commands[command.name or info.name] = command

    for entry in _plugin_entry_points():
        if entry.name in commands:
            continue
        try:
            command = _as_command(entry.name, entry.load())
        except Exception as error:
            from omg.core.tui.components import LOG_WARNING
            LOG_WARNING(f"plugin '{entry.name}' could not be loaded: {error}")
            continue
        if command:
            command.name = command.name or entry.name
            commands[entry.name] = command

    for directory in (plugins_dir(), _LEGACY_DIR):
        for path in sorted(glob.glob(os.path.join(directory, "*.py"))):
            name = os.path.basename(path)[:-3]
            if name.startswith("_") or name in commands:
                continue
            command = _as_command(name, _load_file(name, path))
            if command:
                command.name = command.name or name
                commands[name] = command

    for name, command in commands.items():
        for alias in command.aliases:
            _ALIASES.setdefault(alias, name)
    _CATALOG = commands
    return commands


def reset() -> None:
    global _CATALOG
    _CATALOG = None


def get_command(name: str) -> Command:
    commands = catalog()
    name = name if name in commands else _ALIASES.get(name, name)
    if name not in commands:
        raise exceptions.ModuleNotFoundException(name)
    return commands[name]


def list_commands(include_hidden: bool = True) -> List[Command]:
    commands = sorted(catalog().values(), key=lambda c: (c.order, c.name))
    return [c for c in commands if include_hidden or not c.hidden]


def run_command(name: str, argv: List[str], ctx=None):
    from omg.core.context import Context
    return get_command(name).execute(ctx or Context(), argv)


# ------------------------------------------------------------------ compatibility
def list_modules() -> List[str]:
    return [command.name for command in list_commands()]


def load_module(module_name: str):
    command = get_command(module_name)
    return getattr(command, "module", None) or sys.modules[type(command).__module__]


def call_module(module_name: str, argv: List[str]) -> None:
    run_command(module_name, argv)
