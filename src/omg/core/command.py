"""The command contract.

A command declares what it is (name, icon, help, the kind of arguments it takes) and
how it runs. Help, dashboard, completions and JSON output are derived from it.

    class Pull(Command):
        name, icon, help = "pull", "pull", "Pull repositories"
        repo_args = "many"

        def configure(self, parser):
            add_selector_arguments(parser)

        def run(self, ctx, args):
            return ctx.sync.pull(ctx.select(args))      # -> rendered, or printed as JSON

    COMMAND = Pull()
"""
import argparse
import dataclasses
import json
import sys
from typing import Any, List, Optional

from omg.core.tui.argparser import OmgArgumentParser


class Command:
    name: str = ""
    help: str = ""                 # one line, shown in the dashboard
    description: str = ""          # longer text for `omg help <name>`
    examples: List[str] = []       # "omg list -d" ...
    icon: str = "module"           # key of omg.core.tui.icons
    repo_args: str = "none"        # none | one | many: what positional arguments complete to
    aliases: tuple = ()
    hidden: bool = False           # not shown in the dashboard
    order: int = 100               # dashboard order (inside its group)
    group: str = "other"           # dashboard section: repositories, git, workspace, remote, virtual, settings
    json_capable: bool = False     # supports the global --json flag

    # ------------------------------------------------------------------ API
    def configure(self, parser: argparse.ArgumentParser) -> None:
        """Declare arguments."""

    def run(self, ctx, args: argparse.Namespace) -> Any:
        """Do the work. Return a result to render (or to print as JSON)."""
        raise NotImplementedError

    def render(self, ctx, result: Any) -> None:
        """Display a result for humans. Default: print it when it is a string."""
        if isinstance(result, str):
            print(result)

    # ------------------------------------------------------------ machinery
    def build_parser(self) -> argparse.ArgumentParser:
        description = self.description or self.help
        if self.examples:
            description += "\n\nexamples:\n" + "\n".join(f"  {example}" for example in self.examples)
        parser = OmgArgumentParser(prog=f"omg {self.name}", description=description,
                                   epilog="See 'omg --help' to get further help")
        self.configure(parser)
        return parser

    def parse(self, argv: List[str]) -> argparse.Namespace:
        return self.build_parser().parse_args(argv)

    def execute(self, ctx, argv: List[str]) -> Any:
        args = self.parse(argv)
        result = self.run(ctx, args)
        if ctx.json:
            if not self.json_capable:
                from omg.core.exceptions import OmgException
                raise OmgException(f"'omg {self.name}' does not support --json")
            print(dumps(result))
        else:
            self.render(ctx, result)
        return result


class ModuleCommand(Command):
    """Adapter for historical modules exposing `entrypoint(argv)` (custom commands)."""

    def __init__(self, name: str, module):
        self.name = name
        self.module = module
        self.help = getattr(module, "DESCRIPTION", "") or "custom command"
        self.icon = getattr(module, "ICON", "module")
        self.repo_args = getattr(module, "REPO_ARGS", "none")

    def build_parser(self):
        parser = OmgArgumentParser(prog=f"omg {self.name}", description=self.help, add_help=False)
        return parser

    def execute(self, ctx, argv: List[str]) -> Any:
        return self.module.entrypoint(argv)


# --------------------------------------------------------------------------- #
# JSON
# --------------------------------------------------------------------------- #
def to_jsonable(value: Any) -> Any:
    if hasattr(value, "to_json"):
        return to_jsonable(value.to_json())
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {field.name: to_jsonable(getattr(value, field.name)) for field in dataclasses.fields(value)}
    if isinstance(value, dict):
        return {str(key): to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_jsonable(item) for item in value]
    return value


def dumps(value: Any) -> str:
    return json.dumps(to_jsonable(value), indent=2, ensure_ascii=False, default=str)
