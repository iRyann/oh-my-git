import time
from typing import List

import omg.core.repositories
from omg.core.command import Command
from omg.core.tui.colors import muted, style
from omg.core.tui.components import pad, panel, terminal_width, visible_len
from omg.core.tui.icons import icon
from omg.core.tui.theme import color_mode

_STARTED = time.perf_counter()

LOGO = [
    " ██████╗ ███╗   ███╗ ██████╗ ",
    "██╔═══██╗████╗ ████║██╔════╝ ",
    "██║   ██║██╔████╔██║██║  ███╗",
    "██║   ██║██║╚██╔╝██║██║   ██║",
    "╚██████╔╝██║ ╚═╝ ██║╚██████╔╝",
    " ╚═════╝ ╚═╝     ╚═╝ ╚═════╝ ",
]
LOGO_GRADIENT = ["mauve", "pink", "lavender", "blue", "sapphire", "teal"]

GROUPS = [
    ("repositories", "Repositories", "mauve"),
    ("git", "Git", "peach"),
    ("workspace", "Workspace", "green"),
    ("remote", "Forges", "sapphire"),
    ("virtual", "Virtual repositories", "lavender"),
    ("settings", "Settings", "pink"),
    ("other", "Plugins", "teal"),
]
COLUMN_WIDTH = 58


def _center(line: str, width: int) -> str:
    return pad(line, width, "center").rstrip()


def _entry(command: Command, width: int) -> str:
    left = f"{style(icon(command.icon) or icon('module'), fg='blue')}  {style(command.help, fg='text')}"
    right = style(f"omg {command.name}", fg="peach", bold=True)
    dots = max(1, width - visible_len(left) - visible_len(right) - 2)
    filler = style("·" * dots, fg="surface1") if color_mode() != "none" else " " * dots
    return f"{left} {filler} {right}"


def _blocks(commands: List[Command], width: int) -> List[List[str]]:
    blocks = []
    for key, title, color in GROUPS:
        members = [c for c in commands if (c.group if c.group in dict((g[0], 1) for g in GROUPS) else "other") == key]
        if not members:
            continue
        lines = [style(title, fg=color, bold=True)]
        lines += [_entry(c, width) for c in sorted(members, key=lambda c: (c.order, c.name))]
        blocks.append(lines)
    return blocks


def dashboard(commands: List[Command]) -> None:
    width = terminal_width()
    out = [""]
    for line, color in zip(LOGO, LOGO_GRADIENT) if width >= 40 else []:
        out.append(_center(style(line, fg=color, bold=True), width))
    out += ["", _center(style("oh-my-git", fg="text", bold=True) + muted("  ·  ") +
                        style("a supercharged git repository manager", fg="subtext0", italic=True), width), ""]

    column = min(COLUMN_WIDTH, width - 4)
    blocks = _blocks(commands, column)
    if width >= column * 2 + 8:  # two columns, balanced
        left, right, left_h, right_h = [], [], 0, 0
        for block in blocks:
            if left_h <= right_h:
                left += block + [""]
                left_h += len(block) + 1
            else:
                right += block + [""]
                right_h += len(block) + 1
        margin = " " * max(0, (width - column * 2 - 6) // 2)
        for index in range(max(len(left), len(right))):
            a = left[index] if index < len(left) else ""
            b = right[index] if index < len(right) else ""
            out.append((margin + pad(a, column) + "      " + b).rstrip())
    else:
        margin = " " * max(0, (width - column) // 2)
        for block in blocks:
            out += [margin + line for line in block] + [""]

    repositories = omg.core.repositories.get_repositories()
    tags = {tag for repository in repositories.values() for tag in (repository.get("tags") or [])}
    elapsed = (time.perf_counter() - _STARTED) * 1000
    out.append(_center(style(f"{icon('bolt')} omg", fg="yellow", bold=True) + muted(" tracks ") +
                       style(str(len(repositories)), fg="mauve", bold=True) + muted(" repositories with ") +
                       style(str(len(tags)), fg="mauve", bold=True) + muted(f" tags in {elapsed:.1f}ms"), width))
    out.append(_center(muted("omg help <command>") + style("  for details  ·  ", fg="overlay0") +
                       muted("omg help --global") + style("  for global options", fg="overlay0"), width))
    out.append("")
    print("\n".join(out))


class HelpCommand(Command):
    name = "help"
    icon = "help"
    group = "settings"
    order = 99
    help = "Help about a command"
    description = "omg help shows the dashboard, or the detailed help of some commands."

    def configure(self, parser):
        parser.add_argument("modules", nargs="*", metavar="COMMAND", help="commands to describe (none: dashboard)")
        parser.add_argument("--global", dest="global_options", action="store_true", help="describe the global options")

    def run(self, ctx, args):
        from omg.modules import get_command, list_commands
        if args.global_options:
            from omg.cli import GLOBAL_OPTIONS
            print(GLOBAL_OPTIONS)
            return
        if not args.modules:
            dashboard(list_commands(include_hidden=False))
            return
        commands = [get_command(name) for name in args.modules]
        for command in commands:
            print()
            print(panel([style(command.help, fg="subtext1")], title=f"{icon(command.icon)} omg {command.name}",
                        title_color="blue", color="surface2"))
            print()
            print(command.build_parser().format_help())


COMMAND = HelpCommand()
