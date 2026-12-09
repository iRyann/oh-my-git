"""argparse.ArgumentParser with Catppuccin-colored help and errors."""
import argparse
import re
import sys

from omg.core.tui.colors import style
from omg.core.tui.theme import color_mode

_OPTION_RE = re.compile(r"(?<![\w-])(--?[A-Za-z][\w-]*)")


def _colorize_help(help_text: str) -> str:
    if color_mode() == "none":
        return help_text
    lines = help_text.split("\n")
    out = []
    in_section = False
    for line in lines:
        if line.startswith("usage:"):
            head, rest = line[:6], line[6:]
            rest = _OPTION_RE.sub(lambda m: style(m.group(1), fg="peach"), rest)
            rest = re.sub(r"(omg \w+)", lambda m: style(m.group(1), fg="blue", bold=True), rest, count=1)
            out.append(style(head, fg="mauve", bold=True) + rest)
            continue
        if line and not line.startswith(" ") and line.endswith(":"):
            in_section = True
            out.append(style(line, fg="mauve", bold=True))
            continue
        if in_section and line.startswith("  ") and line.strip():
            # split "  invocation    help text"
            match = re.match(r"^(\s+)(\S.*?)(\s{2,}.*)?$", line)
            if match and not re.match(r"^\s{6,}", line):
                indent, invocation, help_part = match.group(1), match.group(2), match.group(3) or ""
                if invocation.startswith("-"):
                    invocation = _OPTION_RE.sub(lambda m: style(m.group(1), fg="peach", bold=True), invocation)
                else:
                    invocation = style(invocation, fg="teal", bold=True)
                out.append(indent + invocation + style(help_part, fg="subtext1"))
                continue
            out.append(style(line, fg="subtext1"))
            continue
        if line.startswith("See '"):
            out.append(style(line, fg="overlay1", italic=True))
            continue
        out.append(line)
    return "\n".join(out)


class OmgArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("formatter_class",
                          lambda prog: argparse.RawDescriptionHelpFormatter(prog, max_help_position=36))
        super().__init__(*args, **kwargs)

    def format_help(self) -> str:
        return _colorize_help(super().format_help())

    def format_usage(self) -> str:
        return _colorize_help(super().format_usage())

    def error(self, message: str):
        # imported lazily to avoid an import cycle
        from omg.core.tui.components import LOG_ERROR
        self.print_usage(sys.stderr)
        LOG_ERROR(message)
        sys.exit(2)
