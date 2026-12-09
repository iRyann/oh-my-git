"""Text styling helpers based on the Catppuccin palette (see theme.py)."""
from omg.core.tui.theme import escape, color_mode

RESET = "\x1b[0m"

_ATTRIBUTES = {"bold": "1", "dim": "2", "italic": "3", "underline": "4", "strike": "9"}


def style(text, fg: str = None, bg: str = None, bold: bool = False, dim: bool = False,
          italic: bool = False, underline: bool = False, strike: bool = False) -> str:
    text = str(text)
    if color_mode() == "none":
        return text
    prefix = ""
    for name, enabled in (("bold", bold), ("dim", dim), ("italic", italic),
                          ("underline", underline), ("strike", strike)):
        if enabled:
            prefix += f"\x1b[{_ATTRIBUTES[name]}m"
    if fg:
        prefix += escape(fg)
    if bg:
        prefix += escape(bg, background=True)
    if not prefix:
        return text
    # re-apply the style after nested resets so composed strings keep their colors
    return prefix + text.replace(RESET, RESET + prefix) + RESET


def _painter(color: str):
    def paint(text, **kwargs) -> str:
        return style(text, fg=color, **kwargs)
    paint.__name__ = color
    return paint


# historical API (kept for custom modules) mapped on catppuccin colors
blue = _painter("blue")
green = _painter("green")
yellow = _painter("yellow")
red = _painter("red")

# catppuccin accents
mauve = _painter("mauve")
peach = _painter("peach")
teal = _painter("teal")
sky = _painter("sky")
sapphire = _painter("sapphire")
lavender = _painter("lavender")
pink = _painter("pink")
maroon = _painter("maroon")
flamingo = _painter("flamingo")
rosewater = _painter("rosewater")

# neutrals
text = _painter("text")
subtext = _painter("subtext0")
muted = _painter("overlay1")
faint = _painter("surface2")
