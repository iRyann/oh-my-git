"""Rendering helpers for git status (shared by list, info, pull...)."""
from omg.core.git import RepositoryStatus
from omg.core.tui.colors import style
from omg.core.tui.icons import icon

STATE_COLORS = {
    "clean": "green",
    "ahead": "sapphire",
    "behind": "sky",
    "diverged": "peach",
    "dirty": "yellow",
    "conflict": "red",
    "error": "red",
    "missing": "overlay0",
    "virtual": "lavender",
}

STATE_LABELS = {
    "clean": "clean",
    "ahead": "to push",
    "behind": "to pull",
    "diverged": "diverged",
    "dirty": "dirty",
    "conflict": "conflicts",
    "error": "error",
    "missing": "missing",
    "virtual": "virtual",
}


def state_dot(status: RepositoryStatus) -> str:
    if status is None:
        return style(icon("dot_empty"), fg="overlay0")
    glyph = {"missing": icon("dot_empty"), "virtual": icon("cloud")}.get(status.state, icon("dot"))
    return style(glyph, fg=STATE_COLORS[status.state])


def branch_label(status: RepositoryStatus) -> str:
    if status is None or not status.healthy:
        return style("—", fg="overlay0")
    color = "peach" if status.detached else "mauve"
    return style(f"{icon('branch')} {status.branch}", fg=color)


def changes_label(status: RepositoryStatus) -> str:
    """lualine 'diff' like component: +staged ~modified -deleted ?untracked !conflicts."""
    if status is None:
        return ""
    if not status.exists:
        return style("not found on disk", fg="overlay0", italic=True)
    if status.state == "virtual":
        return style("virtual", fg="lavender", italic=True)
    if not status.healthy:
        return style(status.error or "not a git repository", fg="red", italic=True)
    parts = []
    for count, symbol, color in ((status.conflicts, "!", "red"), (status.staged, "+", "green"),
                                 (status.modified, "~", "yellow"), (status.deleted, "-", "red"),
                                 (status.untracked, "?", "blue")):
        if count:
            parts.append(style(f"{symbol}{count}", fg=color))
    if status.stashes:
        parts.append(style(f"{icon('stash')} {status.stashes}", fg="lavender"))
    if not parts:
        return style(icon("ok"), fg="green")
    return " ".join(parts)


def sync_label(status: RepositoryStatus) -> str:
    """Starship-like ahead/behind indicator."""
    if status is None or not status.healthy or status.virtual:
        return ""
    if not status.upstream:
        return style("no upstream", fg="overlay0", italic=True) if status.branch != "detached" else ""
    parts = []
    if status.ahead:
        parts.append(style(f"⇡{status.ahead}", fg="sapphire"))
    if status.behind:
        parts.append(style(f"⇣{status.behind}", fg="sky"))
    return " ".join(parts) if parts else style("≡", fg="overlay1")
