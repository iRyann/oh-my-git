"""Rendering of multi-repository operations (pull, fetch, exec...)."""
import sys
from typing import List

from omg.core.tui.colors import muted, style
from omg.core.tui.components import pad, plural, terminal_width, truncate, visible_len
from omg.core.tui.icons import icon

OUTCOME_STYLES = {
    # state: (glyph, color, summary label)
    "updated": ("pull", "sky", "updated"),
    "uptodate": ("ok", "green", "up to date"),
    "ok": ("ok", "green", "succeeded"),
    "skipped": ("dot_empty", "overlay1", "skipped"),
    "failed": ("error", "red", "failed"),
}


class LiveReport:
    """Prints one line per repository as soon as it is done (operations run in parallel)."""

    def __init__(self, aliases: List[str], stream=None):
        self.width = max((visible_len(a) for a in aliases), default=4)
        self.stream = stream or sys.stdout
        self.room = max(20, terminal_width() - self.width - 8)

    def line(self, outcome) -> str:
        glyph, color, _ = OUTCOME_STYLES.get(outcome.state, OUTCOME_STYLES["ok"])
        if outcome.state == "updated" and outcome.new_commits:
            message = style(f"⇣ {outcome.message}", fg="sky")
            if outcome.before and outcome.after:
                message += muted(f"  {outcome.before[:7]} → {outcome.after[:7]}")
        elif outcome.state == "failed":
            message = style(truncate(outcome.message, self.room), fg="red")
        elif outcome.state == "skipped":
            message = style(f"skipped · {outcome.message}", fg="overlay1", italic=True)
        else:
            message = muted(outcome.message)
        return f" {style(icon(glyph), fg=color)} {pad(style(outcome.alias, fg='blue', bold=True), self.width)}  {message}"

    def __call__(self, outcome) -> None:
        print(self.line(outcome), file=self.stream, flush=True)


def summary(outcomes, elapsed: float) -> str:
    parts = [style(f"{icon('bolt')} {plural(len(outcomes), 'repository', 'repositories')}", fg="mauve", bold=True)]
    for state in ("updated", "uptodate", "ok", "skipped", "failed"):
        count = sum(1 for o in outcomes if o.state == state)
        if count:
            parts.append(style(f"{count} {OUTCOME_STYLES[state][2]}", fg=OUTCOME_STYLES[state][1]))
    parts.append(muted(f"in {elapsed:.1f}s"))
    return " " + muted("  ·  ").join(parts)
