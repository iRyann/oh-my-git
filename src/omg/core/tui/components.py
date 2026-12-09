"""Reusable TUI building blocks: log lines, pills, panels, tables...

The look is inspired by LazyVim with the Catppuccin colorscheme: rounded borders,
lualine-like "bubble" pills, muted neutrals and colorful accents.
"""
import re
import shutil
import sys
import time
import unicodedata
from typing import Callable, Iterable, List, Optional, Sequence

from omg.core.tui.colors import style, blue, green, yellow, red, mauve, peach, muted, subtext
from omg.core.tui.icons import icon
from omg.core.tui.theme import accent_for, color_mode

APP_NAME = "omg"

# --------------------------------------------------------------------------- #
# text measurement
# --------------------------------------------------------------------------- #
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def strip_ansi(string: str) -> str:
    return _ANSI_RE.sub("", string)


def _char_width(char: str) -> int:
    if unicodedata.combining(char) or char in "‍️︎":
        return 0
    if unicodedata.east_asian_width(char) in ("W", "F"):
        return 2
    return 1


def visible_len(string: str) -> int:
    return sum(_char_width(c) for c in strip_ansi(str(string)))


def truncate(string: str, width: int, ellipsis: str = "…") -> str:
    """Truncate a plain (uncolored) string to a visible width."""
    string = str(string)
    if visible_len(string) <= width:
        return string
    if width <= 0:
        return ""
    out, used = "", 0
    for char in string:
        w = _char_width(char)
        if used + w > width - 1:
            break
        out += char
        used += w
    return out + ellipsis


def pad(string: str, width: int, align: str = "left") -> str:
    gap = max(0, width - visible_len(string))
    if align == "right":
        return " " * gap + string
    if align == "center":
        return " " * (gap // 2) + string + " " * (gap - gap // 2)
    return string + " " * gap


def terminal_width(default: int = 100) -> int:
    return shutil.get_terminal_size((default, 24)).columns


def plural(count: int, singular: str, plural_form: str = None) -> str:
    return f"{count} {singular if count == 1 else (plural_form or singular + 's')}"


def relative_time(timestamp: Optional[int]) -> str:
    if not timestamp:
        return "never"
    delta = max(0, int(time.time()) - int(timestamp))
    for unit, seconds in (("y", 31536000), ("mo", 2592000), ("w", 604800),
                          ("d", 86400), ("h", 3600), ("m", 60)):
        if delta >= seconds:
            return f"{delta // seconds}{unit} ago"
    return "just now"


# --------------------------------------------------------------------------- #
# atoms
# --------------------------------------------------------------------------- #
def pill(content: str, color: str = "mauve", fg: str = "crust", bold: bool = True) -> str:
    """A lualine-like rounded 'bubble'."""
    if color_mode() == "none":
        return f"[{content}]"
    left, right = icon("sep_left"), icon("sep_right")
    body = style(f" {content} ", fg=fg, bg=color, bold=bold)
    if not left:
        return body
    return style(left, fg=color) + body + style(right, fg=color)


def chip(content: str, color: str = None) -> str:
    """A discreet colored label (used for tags)."""
    color = color or accent_for(content)
    if color_mode() == "none":
        return f"#{content}"
    return style(f"{icon('tag')} {content}", fg=color)


def chips(labels: Optional[Iterable[str]]) -> str:
    return " ".join(chip(label) for label in (labels or []))


def key_hint(key: str, label: str) -> str:
    return f"{style(key, fg='peach', bold=True)} {muted(label)}"


def rule(width: int = None, color: str = "surface1", char: str = "─") -> str:
    return style(char * (width or terminal_width()), fg=color)


def section(title: str, color: str = "mauve", glyph: str = None, width: int = None) -> str:
    """'  Title ──────────' heading."""
    head = f"{icon(glyph) + ' ' if glyph else ''}{title}"
    width = width or min(terminal_width(), 100)
    line_len = max(2, width - visible_len(head) - 3)
    return f"{style(head, fg=color, bold=True)} {rule(line_len)}"


def gauge(parts: Sequence[tuple], width: int = 40) -> str:
    """Horizontal stacked bar. parts = [(ratio, color), ...]."""
    if color_mode() == "none":
        return ""
    out, used = "", 0
    for index, (ratio, color) in enumerate(parts):
        cells = width - used if index == len(parts) - 1 else round(ratio * width)
        cells = max(0, min(cells, width - used))
        out += style("━" * cells, fg=color)
        used += cells
    return out


# --------------------------------------------------------------------------- #
# containers
# --------------------------------------------------------------------------- #
def panel(lines: Sequence[str], title: str = "", color: str = "surface2", title_color: str = "mauve",
          width: int = None, footer: str = "", padding: int = 1) -> str:
    """A rounded box, like LazyVim's floating windows."""
    lines = list(lines)
    inner = max([visible_len(line) for line in lines] + [visible_len(title) + 2, visible_len(footer) + 2, 10])
    inner += padding * 2
    max_inner = (width or terminal_width()) - 2
    inner = min(inner, max_inner) if width is None else max_inner

    border = lambda s: style(s, fg=color)
    if title:
        head_title = style(f" {title} ", fg=title_color, bold=True)
        top = border("╭─") + head_title + border("─" * max(0, inner - 1 - visible_len(head_title)) + "╮")
    else:
        top = border("╭" + "─" * inner + "╮")
    if footer:
        foot = muted(f" {footer} ")
        bottom = border("╰" + "─" * max(0, inner - 1 - visible_len(foot))) + foot + border("─╯")
    else:
        bottom = border("╰" + "─" * inner + "╯")

    body = []
    for line in lines:
        if visible_len(line) > inner - padding * 2:
            # avoid breaking the frame: drop colors and truncate
            line = truncate(strip_ansi(line), inner - padding * 2)
        body.append(border("│") + " " * padding + pad(line, inner - padding * 2) + " " * padding + border("│"))
    return "\n".join([top] + body + [bottom])


def key_values(pairs: Sequence[tuple], key_color: str = "subtext0", gap: int = 2) -> List[str]:
    """Aligned 'icon key   value' lines. pairs = [(icon_name, key, value), ...]."""
    pairs = [p for p in pairs if p is not None]
    key_width = max([visible_len(k) for _, k, _ in pairs] + [0])
    lines = []
    for glyph, key, value in pairs:
        glyph_str = style(icon(glyph), fg="lavender") + " " if glyph else ""
        lines.append(f"{glyph_str}{style(pad(key, key_width), fg=key_color)}{' ' * gap}{value}")
    return lines


def table(headers: Sequence[str], rows: Sequence[Sequence[str]], aligns: Sequence[str] = None,
          gap: int = 2, indent: int = 1, header_color: str = "subtext0") -> str:
    """Borderless aligned table with a dim header underline (lazy.nvim style)."""
    columns = len(headers)
    aligns = aligns or ["left"] * columns
    widths = [visible_len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], visible_len(cell))
    spacer = " " * gap
    margin = " " * indent
    out = [margin + spacer.join(style(pad(h, widths[i], aligns[i]), fg=header_color, bold=True)
                                for i, h in enumerate(headers)).rstrip()]
    out.append(margin + style("─" * (sum(widths) + gap * (columns - 1)), fg="surface1"))
    for row in rows:
        out.append(margin + spacer.join(pad(cell, widths[i], aligns[i]) for i, cell in enumerate(row)).rstrip())
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# logging
# --------------------------------------------------------------------------- #
_LEVELS = {
    # level: (badge color, glyph)
    "info": ("blue", "info"),
    "success": ("green", "ok"),
    "warning": ("yellow", "warning"),
    "error": ("red", "error"),
    "dev": ("mauve", "code"),
}


def _badge(level: str) -> str:
    color, glyph = _LEVELS.get(level, _LEVELS["info"])
    return pill(f"{icon(glyph)} {APP_NAME}", color=color)


def LOG(message: str, color: Callable = None, level: str = None) -> None:
    """Print a notification line. `color` is kept for backward compatibility."""
    if level is None:
        level = {green: "success", yellow: "warning", red: "error"}.get(color, "info")
    stream = sys.stderr if level in ("warning", "error") else sys.stdout
    print(f"{_badge(level)} {message}", file=stream)


def LOG_SUCCESS(message: str) -> None:
    LOG(message, level="success")


def LOG_WARNING(message: str) -> None:
    LOG(message, level="warning")


def LOG_ERROR(message: str) -> None:
    LOG(message, level="error")


def LOG_DEV(message: str, color: Callable = blue) -> None:
    print(f'{_badge("dev")} {style("DEV", fg="mauve", bold=True)} {message}', file=sys.stderr)


def LOG_DEV_WARNING(message: str) -> None:
    LOG_DEV(message, yellow)


def LOG_DEV_INFO(message: str) -> None:
    LOG_DEV(message, green)


def ask(question: str, default_yes: bool = False) -> bool:
    """Styled Y/n prompt. Only an explicit 'Y' (or empty when default_yes) means yes."""
    hint = "Y/n" if default_yes else "y/N"
    prompt = f"{pill(icon('question') + ' ' + APP_NAME, color='peach')} {question} {muted('(' + hint + ')')} "
    answer = input(prompt).strip()
    if not answer:
        return default_yes
    return answer in ("Y", "y", "yes", "Yes")


# --------------------------------------------------------------------------- #
# messages
# --------------------------------------------------------------------------- #
PROCEED_QUESTION_MESSAGE = "Do you still want to proceed ?"


def alias(name: str) -> str:
    return style(name, fg="blue", bold=True)


def MODULE_NOT_FOUND_MESSAGE(module_name: str) -> str:
    return (f"'{peach(module_name)}' is not an {APP_NAME} command. "
            f"See '{mauve(APP_NAME + ' --help')}'\n"
            f"{muted('It may be because the associated module can not be found.')}")


def MODULE_ENTRYPOINT_NOT_FOUND_MESSAGE(module_name: str) -> str:
    return f"the entrypoint of the module associated to '{peach(module_name)}' can not be found."


def ADDING_REPO_TO_REGISTER_MESSAGE(remote_url: str, alias_name: str, tags: List[str] = None) -> str:
    tags_part = f" with the tags {chips(tags)}" if tags else ""
    return f"Adding {muted(remote_url)} to the register as {alias(alias_name)}{tags_part}"


def REPOSITORY_NAME_ALREADY_EXISTS_MESSAGE(alias_name: str) -> str:
    return f"An existing repository is already named {yellow(alias_name)}"


NEW_REPOSITORY_NAME_QUESTION_ALIAS = "Enter a new name for the repository : "


def REPOSITORY_DOES_NOT_EXIST_MESSAGE(alias_name: str) -> str:
    if alias_name == ".":
        return (f"The current directory is not inside a registered repository. "
                f"Register it with '{mauve(APP_NAME + ' find .')}'")
    return f"The repository '{peach(alias_name)}' does not exist. See '{mauve(APP_NAME + ' list')}'"


def REPOSITORY_PULL_MESSAGE(alias_name: str, origin: str) -> str:
    return f"pulling from {muted(origin)} into {alias(alias_name)}"


SYSTEM_CALL_ERROR_MESSAGE = "An error occured during a system call."


def PATH_DOES_NOT_EXIST_MESSAGE(path: str) -> str:
    return f"The following path does not exist : {peach(path)}"


def grapheme_count(string: str) -> int:
    """Number of user-perceived characters (approximation of Unicode grapheme clusters).

    Handles combining marks, variation selectors, ZWJ sequences, skin tones, tags
    and flags (regional indicator pairs), which is what icons are made of.
    """
    count = 0
    previous = ""
    pending_regional = False
    for char in string:
        code = ord(char)
        extends = (unicodedata.category(char) in ("Mn", "Me", "Mc")
                   or char in "‍︎️"
                   or 0x1F3FB <= code <= 0x1F3FF          # skin tones
                   or 0xE0020 <= code <= 0xE007F          # tags (subdivision flags)
                   or previous == "‍")                # joined by a ZWJ
        if 0x1F1E6 <= code <= 0x1F1FF:                   # regional indicators: pairs make a flag
            if pending_regional:
                extends, pending_regional = True, False
            else:
                pending_regional = True
        else:
            pending_regional = False
        if not extends or count == 0:
            count += 1
        previous = char
    return count
