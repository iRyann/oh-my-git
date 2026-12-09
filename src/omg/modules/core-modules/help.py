import importlib
import time
from typing import List

import omg.core.repositories
from omg.core.exceptions import ModuleNotFoundException
from omg.core.tui.argparser import OmgArgumentParser
from omg.core.tui.colors import style, muted
from omg.core.tui.components import pad, panel, terminal_width, visible_len
from omg.core.tui.icons import icon
from omg.core.tui.theme import color_mode
from omg.modules import call_module, list_modules

DESCRIPTION = "show this dashboard, or the help of specific commands"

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

# command: (icon, short description). Order matters (dashboard order).
COMMANDS = {
    "list":     ("list", "List repositories & their status"),
    "info":     ("info_cmd", "Repository dashboard"),
    "find":     ("find", "Discover repositories on disk"),
    "clone":    ("clone", "Clone & register a repository"),
    "pull":     ("pull", "Pull repositories (by alias, tag, path)"),
    "cd":       ("cd", "Open a shell inside a repository"),
    "edit":     ("edit", "Open a repository in your editor"),
    "commit":   ("commit_cmd", "Commit in a repository"),
    "origin":   ("origin", "Open / show the remote origin"),
    "run":      ("run", "Run a script from .omg/scripts.json"),
    "tag":      ("tag_cmd", "Add / remove tags"),
    "icon":     ("icon", "Decorate a repository with icons"),
    "rename":   ("rename", "Rename an alias and/or a directory"),
    "rm":       ("rm", "Forget or delete repositories"),
    "legacy":   ("legacy", "Run any git command in a repository"),
    "config":   ("config", "Settings: theme, editor, shell..."),
    "help":     ("help", "Help about a command"),
}
HIDDEN = {"autocomplete"}


def _describe(module: str) -> tuple:
    if module in COMMANDS:
        return COMMANDS[module]
    try:
        description = getattr(importlib.import_module(module), "DESCRIPTION", "") or "custom module"
    except Exception:
        description = "custom module"
    return "module", description


def _center(line: str, width: int) -> str:
    return pad(line, width, "center").rstrip()


def dashboard() -> None:
    width = terminal_width()
    content_width = min(width, 72)
    out = [""]

    if width >= 40:
        for line, color in zip(LOGO, LOGO_GRADIENT):
            out.append(_center(style(line, fg=color, bold=True), width))
    else:
        out.append(_center(style("oh-my-git", fg="mauve", bold=True), width))
    out.append("")
    out.append(_center(style("oh-my-git", fg="text", bold=True) + muted("  ·  ") +
                       style("a supercharged git repository manager", fg="subtext0", italic=True), width))
    out.append("")

    modules = [m for m in COMMANDS if m in list_modules()] + \
              sorted(m for m in list_modules() if m not in COMMANDS and m not in HIDDEN)
    entries = []
    for module in modules:
        glyph, description = _describe(module)
        left = f"{style(icon(glyph), fg='blue')}  {style(description, fg='text')}"
        right = style(f"omg {module}", fg="peach", bold=True)
        entries.append((left, right))
    inner = min(content_width, max(visible_len(l) + visible_len(r) for l, r in entries) + 6)
    margin = " " * max(0, (width - inner) // 2)
    for left, right in entries:
        dots = max(1, inner - visible_len(left) - visible_len(right) - 2)
        out.append(margin + left + " " + style("·" * dots if color_mode() != "none" else " " * dots, fg="surface1")
                   + " " + right)

    out.append("")
    repositories = omg.core.repositories.get_repositories()
    tags = {tag for repository in repositories.values() for tag in (repository.get("tags") or [])}
    elapsed = (time.perf_counter() - _STARTED) * 1000
    footer = (style(f"{icon('bolt')} omg", fg="yellow", bold=True) + muted(" tracks ") +
              style(str(len(repositories)), fg="mauve", bold=True) +
              muted(f" repositories with ") + style(str(len(tags)), fg="mauve", bold=True) +
              muted(f" tags in {elapsed:.1f}ms"))
    out.append(_center(footer, width))
    out.append(_center(muted("omg help <command>") + style("  for details", fg="overlay0"), width))
    out.append("")
    print("\n".join(out))


def entrypoint(argv: List[str]) -> None:
    # init parser
    parser = OmgArgumentParser(
                        prog='omg help',
                        description='omg help allows you display specific help about omg modules')

    # add arguments
    parser.add_argument("modules",
                        help="the commands to describe (none for the dashboard)",
                        nargs="*",
                        type=str,
                        default=None)

    # parse argv
    args = parser.parse_args(argv)

    if not args.modules:
        dashboard()
        return

    modules_list = list_modules()
    for module in args.modules:
        if module not in modules_list:
            raise ModuleNotFoundException(module)

    for module in args.modules:
        glyph, description = _describe(module)
        print()
        print(panel([style(description, fg="subtext1")],
                    title=f"{icon(glyph)} omg {module}", title_color="blue", color="surface2"))
        print()
        try:
            call_module(module, ["--help"])
        except SystemExit:
            pass
