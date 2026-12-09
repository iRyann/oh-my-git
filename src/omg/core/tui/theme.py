"""Catppuccin palettes and terminal capability detection.

The flavour is picked from (by priority):
    1. the OMG_THEME environment variable
    2. the "theme" field of ~/.omg/config.json
    3. "mocha" (default)

Colors are disabled when NO_COLOR is set, when OMG_COLOR=never, or when stdout is
not a terminal (unless OMG_COLOR=always / FORCE_COLOR is set).
"""
import os
import sys
from functools import lru_cache
from typing import Dict, Tuple

FLAVOURS: Dict[str, Dict[str, str]] = {
    "mocha": {
        "rosewater": "f5e0dc", "flamingo": "f2cdcd", "pink": "f5c2e7", "mauve": "cba6f7",
        "red": "f38ba8", "maroon": "eba0ac", "peach": "fab387", "yellow": "f9e2af",
        "green": "a6e3a1", "teal": "94e2d5", "sky": "89dceb", "sapphire": "74c7ec",
        "blue": "89b4fa", "lavender": "b4befe", "text": "cdd6f4", "subtext1": "bac2de",
        "subtext0": "a6adc8", "overlay2": "9399b2", "overlay1": "7f849c", "overlay0": "6c7086",
        "surface2": "585b70", "surface1": "45475a", "surface0": "313244", "base": "1e1e2e",
        "mantle": "181825", "crust": "11111b",
    },
    "macchiato": {
        "rosewater": "f4dbd6", "flamingo": "f0c6c6", "pink": "f5bde6", "mauve": "c6a0f6",
        "red": "ed8796", "maroon": "ee99a0", "peach": "f5a97f", "yellow": "eed49f",
        "green": "a6da95", "teal": "8bd5ca", "sky": "91d7e3", "sapphire": "7dc4e4",
        "blue": "8aadf4", "lavender": "b7bdf8", "text": "cad3f5", "subtext1": "b8c0e0",
        "subtext0": "a5adcb", "overlay2": "939ab7", "overlay1": "8087a2", "overlay0": "6e738d",
        "surface2": "5b6078", "surface1": "494d64", "surface0": "363a4f", "base": "24273a",
        "mantle": "1e2030", "crust": "181926",
    },
    "frappe": {
        "rosewater": "f2d5cf", "flamingo": "eebebe", "pink": "f4b8e4", "mauve": "ca9ee6",
        "red": "e78284", "maroon": "ea999c", "peach": "ef9f76", "yellow": "e5c890",
        "green": "a6d189", "teal": "81c8be", "sky": "99d1db", "sapphire": "85c1dc",
        "blue": "8caaee", "lavender": "babbf1", "text": "c6d0f5", "subtext1": "b5bfe2",
        "subtext0": "a5adce", "overlay2": "949cbb", "overlay1": "838ba7", "overlay0": "737994",
        "surface2": "626880", "surface1": "51576d", "surface0": "414559", "base": "303446",
        "mantle": "292c3c", "crust": "232634",
    },
    "latte": {
        "rosewater": "dc8a78", "flamingo": "dd7878", "pink": "ea76cb", "mauve": "8839ef",
        "red": "d20f39", "maroon": "e64553", "peach": "fe640b", "yellow": "df8e1d",
        "green": "40a02b", "teal": "179299", "sky": "04a5e5", "sapphire": "209fb5",
        "blue": "1e66f5", "lavender": "7287fd", "text": "4c4f69", "subtext1": "5c5f77",
        "subtext0": "6c6f85", "overlay2": "7c7f93", "overlay1": "8c8fa1", "overlay0": "9ca0b0",
        "surface2": "acb0be", "surface1": "bcc0cc", "surface0": "ccd0da", "base": "eff1f5",
        "mantle": "e6e9ef", "crust": "dce0e8",
    },
}

DEFAULT_FLAVOUR = "mocha"

# accents used to give each tag / language a stable color
ACCENTS = ["mauve", "blue", "teal", "peach", "pink", "green", "sapphire", "yellow", "lavender", "maroon", "sky", "flamingo"]


def _user_config(field: str):
    # imported lazily to avoid circular imports (config -> exceptions -> tui)
    try:
        import omg.core.config as config
        return config.get_config(field)
    except Exception:
        return None


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on", "always")


@lru_cache(maxsize=None)
def flavour_name() -> str:
    name = os.environ.get("OMG_THEME") or _user_config("theme") or DEFAULT_FLAVOUR
    name = str(name).lower()
    return name if name in FLAVOURS else DEFAULT_FLAVOUR


def palette() -> Dict[str, str]:
    return FLAVOURS[flavour_name()]


@lru_cache(maxsize=None)
def color_mode() -> str:
    """Return 'none', '256' or 'truecolor'."""
    forced = os.environ.get("OMG_COLOR", "").lower()
    if "NO_COLOR" in os.environ or forced == "never":
        return "none"
    if forced != "always" and not os.environ.get("FORCE_COLOR") and not sys.stdout.isatty():
        return "none"
    colorterm = os.environ.get("COLORTERM", "").lower()
    term = os.environ.get("TERM", "").lower()
    if colorterm in ("truecolor", "24bit") or "direct" in term or os.environ.get("WT_SESSION") \
            or os.environ.get("TERM_PROGRAM") in ("iTerm.app", "WezTerm", "vscode", "ghostty"):
        return "truecolor"
    if term == "dumb":
        return "none"
    return "256"


@lru_cache(maxsize=None)
def nerd_font() -> bool:
    env = os.environ.get("OMG_NERD_FONT")
    if env is not None:
        return _truthy(env)
    configured = _user_config("nerd-font")
    if configured in (None, ""):
        return True
    return _truthy(configured)


def hex_to_rgb(value: str) -> Tuple[int, int, int]:
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _rgb_to_256(r: int, g: int, b: int) -> int:
    # grayscale ramp when the color is (almost) gray
    if abs(r - g) < 10 and abs(g - b) < 10:
        if r < 8:
            return 16
        if r > 248:
            return 231
        return 232 + round((r - 8) / 247 * 24)
    to6 = lambda c: 0 if c < 48 else 1 if c < 115 else (c - 35) // 40
    return 16 + 36 * to6(r) + 6 * to6(g) + to6(b)


@lru_cache(maxsize=None)
def escape(color: str, background: bool = False) -> str:
    """ANSI escape for a palette color name (or a raw 'rrggbb' hex)."""
    mode = color_mode()
    if mode == "none" or not color:
        return ""
    value = palette().get(color, color)
    r, g, b = hex_to_rgb(value)
    layer = 48 if background else 38
    if mode == "truecolor":
        return f"\x1b[{layer};2;{r};{g};{b}m"
    return f"\x1b[{layer};5;{_rgb_to_256(r, g, b)}m"


def accent_for(key: str) -> str:
    """Stable accent color for an arbitrary string (tags, languages...)."""
    h = 0
    for char in key:
        h = (h * 31 + ord(char)) & 0xFFFFFFFF
    return ACCENTS[h % len(ACCENTS)]


def reset() -> None:
    """Forget detected settings (used by tests, or after a config change)."""
    for cached in (flavour_name, color_mode, nerd_font, escape):
        cached.cache_clear()
