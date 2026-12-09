import os
import time
from typing import Dict, List

import omg.core.git
import omg.core.repositories
from omg.core.tui.argparser import OmgArgumentParser
from omg.core.tui.colors import style, muted
from omg.core.tui.components import (LOG, LOG_WARNING, chips, panel, pad, plural, relative_time, table,
                                     terminal_width, truncate, visible_len, key_values)
from omg.core.tui.icons import icon, origin_icon
from omg.core.tui.status import (STATE_COLORS, STATE_LABELS, branch_label, changes_label, state_dot,
                                 sync_label)

DESCRIPTION = "list the registered repositories with their git status"

# sort priority: what needs attention first
STATE_PRIORITY = ["conflict", "error", "dirty", "diverged", "ahead", "behind", "clean", "missing"]


def _display_name(name: str, repository: dict) -> str:
    icons = " ".join(repository.get("icons") or [])
    return style(name, fg="blue", bold=True) + (f" {icons}" if icons else "")


def _short_path(path: str) -> str:
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home) else path


def _sort(names: List[str], repositories: dict, statuses: Dict, key: str) -> List[str]:
    if key == "recent":
        def last(name):
            status = statuses.get(repositories[name]["path"])
            return -(status.last_commit.timestamp if status and status.last_commit else 0)
        return sorted(names, key=lambda n: (last(n), n.lower()))
    if key == "status" and statuses:
        def priority(name):
            status = statuses.get(repositories[name]["path"])
            return STATE_PRIORITY.index(status.state) if status else len(STATE_PRIORITY)
        return sorted(names, key=lambda n: (priority(n), n.lower()))
    return sorted(names, key=str.lower)


def _render_table(names: List[str], repositories: dict, statuses: Dict) -> str:
    width = terminal_width()
    show_status = bool(statuses)
    headers = ["", "repository"]
    if show_status:
        headers += ["branch", "changes", "sync", "last commit"]
    headers += ["tags"]

    rows = []
    for name in names:
        repository = repositories[name]
        status = statuses.get(repository["path"]) if show_status else None
        row = [state_dot(status) if show_status else style(icon("repo"), fg="lavender"),
               _display_name(name, repository)]
        if show_status:
            if status and status.last_commit:
                commit = status.last_commit
                when = style(pad(relative_time(commit.timestamp), 8), fg="overlay1")
                last = f"{when} {style(commit.subject, fg='subtext1')}"
            else:
                last = muted("—")
            row += [branch_label(status), changes_label(status), sync_label(status), last]
        row.append(chips(repository.get("tags")))
        rows.append(row)

    # give the remaining room to the "last commit" column, truncating its subject
    if show_status:
        fixed = sum(max(visible_len(h), max((visible_len(r[i]) for r in rows), default=0)) + 2
                    for i, h in enumerate(headers) if h != "last commit") + 1
        room = max(20, width - fixed - 2)
        index = headers.index("last commit")
        for name, row in zip(names, rows):
            if visible_len(row[index]) > room:
                status = statuses.get(repositories[name]["path"])
                commit = status.last_commit
                when = style(pad(relative_time(commit.timestamp), 8), fg="overlay1")
                subject = truncate(commit.subject, max(1, room - 9))
                row[index] = f"{when} {style(subject, fg='subtext1')}"

    return table(headers, rows, aligns=["left"] * len(headers))


def _render_cards(names: List[str], repositories: dict, statuses: Dict) -> str:
    cards = []
    width = min(terminal_width(), 100)
    for name in names:
        repository = repositories[name]
        status = statuses.get(repository["path"])
        lines = key_values([
            ("folder", "path", style(_short_path(repository["path"]), fg="text")),
            ("globe", "origin", f"{style(origin_icon(repository.get('origin')), fg='lavender')} "
                                f"{style(repository.get('origin') or '—', fg='sapphire', underline=bool(repository.get('origin')))}"),
            ("user", "author", style(repository.get("author") or "—", fg="text")),
        ] + ([
            ("branch", "branch", f"{branch_label(status)}  {sync_label(status)}"),
            ("code", "changes", changes_label(status)),
            ("commit", "last commit",
             f"{style(status.last_commit.hash, fg='peach')} {style(status.last_commit.subject, fg='text')} "
             f"{muted('· ' + relative_time(status.last_commit.timestamp))}" if status and status.last_commit else muted("—")),
        ] if status else []) + ([("tags", "tags", chips(repository.get("tags")))] if repository.get("tags") else []))
        title = f"{icon('repo')} {name}{' ' + ' '.join(repository.get('icons') or []) if repository.get('icons') else ''}"
        color = STATE_COLORS[status.state] if status else "surface2"
        footer = STATE_LABELS[status.state] if status else ""
        cards.append(panel(lines, title=title, color=color, title_color="blue", width=width, footer=footer))
    return "\n".join(cards)


def _render_grid(names: List[str], repositories: dict, statuses: Dict) -> str:
    cells = []
    for name in names:
        repository = repositories[name]
        status = statuses.get(repository["path"])
        prefix = state_dot(status) if statuses else style(icon("repo"), fg="lavender")
        cells.append(f"{prefix} {_display_name(name, repository)}")
    if not cells:
        return ""
    cell_width = max(visible_len(c) for c in cells) + 3
    per_line = max(1, terminal_width() // cell_width)
    lines = []
    for i in range(0, len(cells), per_line):
        lines.append(" " + "".join(pad(c, cell_width) for c in cells[i:i + per_line]).rstrip())
    return "\n".join(lines)


def _summary(names: List[str], repositories: dict, statuses: Dict, elapsed: float) -> str:
    parts = [style(f"{icon('bolt')} {plural(len(names), 'repository', 'repositories')}", fg="mauve", bold=True)]
    if statuses:
        counts: Dict[str, int] = {}
        for name in names:
            status = statuses.get(repositories[name]["path"])
            if status:
                counts[status.state] = counts.get(status.state, 0) + 1
        for state in STATE_PRIORITY:
            if counts.get(state):
                parts.append(style(f"{icon('dot')} {counts[state]} {STATE_LABELS[state]}", fg=STATE_COLORS[state]))
    parts.append(muted(f"in {elapsed * 1000:.0f}ms"))
    return " " + muted("  ·  ").join(parts)


def entrypoint(argv: List[str]) -> None:
    # init parser
    parser = OmgArgumentParser(
                        prog='omg list',
                        description='omg list allows you to list all the repositories registered in omg,\n'
                                    'along with their branch, pending changes, sync state and last commit.',
                        epilog="See 'omg --help' to get further help")

    # display modes
    display = parser.add_mutually_exclusive_group()
    display.add_argument("-l", "--inline", "--long", dest="long", action="store_true",
                         help="display one detailed card per repository")
    display.add_argument("-g", "--grid", action="store_true",
                         help="display a compact grid of repository names")

    parser.add_argument("-S", "--no-status", action="store_true",
                        help="do not query git (faster, registry data only)")
    parser.add_argument("-s", "--sort", choices=["name", "recent", "status"], default="name",
                        help="sort the repositories (default: name)")
    parser.add_argument("-d", "--dirty", action="store_true",
                        help="only show repositories that need attention (changes, unpushed, unpulled...)")

    # filters
    parser.add_argument("-n", "--names", help="filters the repositories by name", nargs="*", type=str)
    parser.add_argument("-p", "--paths", help="filters the repositories by path", nargs="*", type=str)
    parser.add_argument("-a", "--authors", help="filters the repositories by author", nargs="*", type=str)
    parser.add_argument("-t", "--tags", help="filters the repositories by tags", nargs="*", type=str)
    parser.add_argument("-o", "--origins", help="filters the repositories by origin", nargs="*", type=str)

    # parse argv
    args = parser.parse_args(argv)
    started = time.perf_counter()

    # fetch repositories data
    repositories = omg.core.repositories.get_repositories()
    if all(f is None for f in (args.names, args.authors, args.origins, args.tags, args.paths)):
        names = list(repositories.keys())
    else:
        names = omg.core.repositories.get_repositories_filtered(
            args.names, args.authors, args.paths, args.origins, args.tags)

    if not names:
        LOG_WARNING("No repository matches. Register some with "
                    f"{style('omg clone', fg='peach')} or {style('omg find', fg='peach')}.")
        return

    with_status = not args.no_status or args.dirty or args.sort in ("recent", "status")
    statuses = omg.core.git.get_statuses(repositories[n]["path"] for n in names) if with_status else {}

    if args.dirty:
        names = [n for n in names if statuses[repositories[n]["path"]].state not in ("clean", "missing")]
        if not names:
            LOG(f"{icon('ok')} Everything is clean and in sync.", level="success")
            return

    names = _sort(names, repositories, statuses, args.sort)

    if args.long:
        output = _render_cards(names, repositories, statuses)
    elif args.grid:
        output = _render_grid(names, repositories, statuses)
    else:
        output = _render_table(names, repositories, statuses)

    print()
    print(output)
    print()
    print(_summary(names, repositories, statuses, time.perf_counter() - started))
