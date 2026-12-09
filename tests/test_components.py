import pytest

from omg.core.tui.components import grapheme_count, pad, truncate, visible_len


@pytest.mark.parametrize("icon, expected", [
    ("★", 1), ("🚀", 1), ("❤️", 1), ("👍🏽", 1), ("🇫🇷", 1), ("👩‍💻", 1), ("👨‍👩‍👧", 1),
    ("1️⃣", 1), ("é", 1), ("é", 1), ("ab", 2), ("🇫🇷🇩🇪", 2), ("★★", 2),
])
def test_grapheme_count(icon, expected):
    assert grapheme_count(icon) == expected


def test_visible_len_ignores_ansi_and_counts_wide_chars():
    assert visible_len("\x1b[1;31mabc\x1b[0m") == 3
    assert visible_len("🚀") == 2


def test_truncate_and_pad():
    assert truncate("hello world", 6) == "hello…"
    assert truncate("short", 10) == "short"
    assert pad("ab", 5) == "ab   "
    assert pad("ab", 5, "right") == "   ab"
