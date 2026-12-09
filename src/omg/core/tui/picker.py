"""Pick one item interactively: fzf when available, a small built-in fuzzy prompt otherwise.

The UI is written on the terminal (stderr / tty), never on stdout: stdout may be captured
by the shell integration (`cd "$(omg cd --print)"`).
"""
import os
import shutil
import subprocess
import sys
from typing import List, Optional, Sequence, Tuple

from omg.core.tui.colors import muted, style
from omg.core.tui.components import strip_ansi


def fuzzy_score(query: str, candidate: str) -> Optional[int]:
    """Subsequence match score (lower is better), None when it does not match."""
    query, candidate = query.lower(), candidate.lower()
    if not query:
        return 0
    position, score, last = 0, 0, -1
    for char in query:
        found = candidate.find(char, position)
        if found < 0:
            return None
        score += (found - last - 1) + (0 if found else 0)
        last, position = found, found + 1
    return score + (0 if candidate.startswith(query) else 5) + len(candidate) // 10


def filter_items(query: str, items: Sequence[Tuple[str, str]]) -> List[Tuple[str, str]]:
    scored = [(fuzzy_score(query, strip_ansi(label)), key, label) for key, label in items]
    return [(key, label) for score, key, label in sorted((s for s in scored if s[0] is not None), key=lambda s: s[0])]


def pick(items: Sequence[Tuple[str, str]], prompt: str = "repository", query: str = "") -> Optional[str]:
    """items = [(key, label)]. Returns the chosen key (None when cancelled)."""
    if not items:
        return None
    if shutil.which("fzf") and os.isatty(0):
        lines = "\n".join(f"{key}\t{label}" for key, label in items)
        result = subprocess.run(["fzf", "--ansi", "--delimiter=\t", "--with-nth=2..", "--height=40%", "--reverse",
                                 f"--prompt={prompt} › ", f"--query={query}", "--select-1"],
                                input=lines, stdout=subprocess.PIPE, text=True)
        if result.returncode != 0 or not result.stdout.strip():
            return None
        return result.stdout.split("\t", 1)[0].strip()
    return _builtin_pick(items, prompt, query)


def _builtin_pick(items, prompt, query) -> Optional[str]:
    tty = sys.stderr
    while True:
        matches = filter_items(query, items)
        if len(matches) == 1 and query:
            return matches[0][0]
        print(file=tty)
        for index, (key, label) in enumerate(matches[:15], start=1):
            print(f"  {style(str(index).rjust(2), fg='peach')}  {label}", file=tty)
        if len(matches) > 15:
            print(muted(f"  … {len(matches) - 15} more, type to filter"), file=tty)
        if not matches:
            print(muted("  no match"), file=tty)
        tty.write(f"{style(prompt, fg='mauve', bold=True)} {muted('(number, text to filter, empty to cancel)')} › ")
        tty.flush()
        try:
            answer = input().strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if not answer:
            return None
        if answer.isdigit() and 1 <= int(answer) <= min(15, len(matches)):
            return matches[int(answer) - 1][0]
        query = answer
