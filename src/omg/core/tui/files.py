"""Rendering of repository trees (omg ls / tree / shell)."""
import os
from typing import Callable, List

from omg.core.tui.colors import muted, style
from omg.core.tui.icons import icon

EXTENSION_COLORS = {
    ".py": "yellow", ".js": "yellow", ".ts": "blue", ".tsx": "blue", ".jsx": "yellow", ".go": "sapphire",
    ".rs": "peach", ".rb": "red", ".java": "red", ".kt": "mauve", ".c": "blue", ".h": "blue", ".cpp": "blue",
    ".md": "text", ".json": "yellow", ".yml": "pink", ".yaml": "pink", ".toml": "peach", ".sh": "green",
    ".lua": "blue", ".html": "peach", ".css": "sky", ".lock": "overlay1",
}


def entry_label(entry) -> str:
    if entry.is_dir:
        return style(icon("folder") + " " + entry.name + "/", fg="blue", bold=True)
    if entry.type == "commit":
        return style(icon("repo") + " " + entry.name, fg="mauve") + muted(" (submodule)")
    color = EXTENSION_COLORS.get(os.path.splitext(entry.name)[1].lower(), "text")
    label = style(icon("file") + " " + entry.name, fg=color)
    if entry.mode == "120000":
        label += muted(" ↪")
    elif entry.mode == "100755":
        label = style(icon("file") + " " + entry.name, fg="green")
    return label


def listing(entries, width: int = 100) -> List[str]:
    """Columns, like ls."""
    from omg.core.tui.components import pad, visible_len
    labels = [entry_label(e) for e in entries]
    if not labels:
        return [muted("  (empty)")]
    column = max(visible_len(label) for label in labels) + 2
    per_line = max(1, (width - 2) // column)
    rows = (len(labels) + per_line - 1) // per_line
    lines = []
    for row in range(rows):
        cells = [labels[i] for i in range(row, len(labels), rows)]
        lines.append("  " + "".join(pad(cell, column) for cell in cells).rstrip())
    return lines


def tree(list_dir: Callable, path: str, depth: int, prefix: str = "") -> List[str]:
    """'├── name' lines, directories first. list_dir(path) -> entries."""
    lines = []
    entries = list_dir(path)
    for index, entry in enumerate(entries):
        last = index == len(entries) - 1
        lines.append(muted(prefix + ("└── " if last else "├── ")) + entry_label(entry))
        if entry.is_dir and depth > 1:
            lines += tree(list_dir, entry.path, depth - 1, prefix + ("    " if last else "│   "))
    return lines


def is_binary(data: bytes) -> bool:
    return b"\0" in data[:8000]


def human_size(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
