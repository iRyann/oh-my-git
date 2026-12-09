import os
from typing import List

import omg.core.git as git
import omg.core.repositories
from omg.core.exceptions import RepositoryDoesNotExistsException
from omg.core.tui.argparser import OmgArgumentParser
from omg.core.tui.colors import style, muted
from omg.core.tui.components import (REPOSITORY_DOES_NOT_EXIST_MESSAGE, chips, gauge, key_values, pad, panel,
                                     plural, relative_time, section, terminal_width, truncate, visible_len)
from omg.core.tui.icons import icon, origin_icon
from omg.core.tui.status import STATE_COLORS, STATE_LABELS, branch_label, changes_label, sync_label
from omg.core.tui.theme import accent_for

DESCRIPTION = "show a detailed dashboard about a repository"


def _repository_name(repository: dict) -> str:
    return next((name for name, candidate in omg.core.repositories.get_repositories().items()
                 if candidate is repository), os.path.basename(repository["path"]))


def entrypoint(argv: List[str]) -> None:
    parser = OmgArgumentParser(
        prog="omg info",
        description="omg info displays a dashboard about a repository: location, origin, branch,\n"
                    "pending changes, latest release, languages, contributors and recent commits.",
        epilog="See 'omg --help' to get further help")
    parser.add_argument("repository_proxy", help="alias or path of the repository (default: current directory)",
                        nargs="?", type=str, default=".")
    parser.add_argument("-c", "--commits", help="number of recent commits to show (default: 5)", type=int, default=5)
    args = parser.parse_args(argv)

    repository = omg.core.repositories.get_repository_from_proxy(args.repository_proxy)
    if not repository:
        raise RepositoryDoesNotExistsException(REPOSITORY_DOES_NOT_EXIST_MESSAGE(args.repository_proxy))

    name = _repository_name(repository)
    path = repository["path"]
    status = git.get_status(path)
    width = min(terminal_width(), 100)

    # ---------------------------------------------------------------- header
    home = os.path.expanduser("~")
    short_path = "~" + path[len(home):] if path.startswith(home) else path
    origin = repository.get("origin") or ""
    readme, summary = git.get_readme_summary(path) if status.exists else ("", "")
    icons = " ".join(repository.get("icons") or [])

    overview = []
    if summary:
        overview += [style(truncate(summary, width - 6), fg="subtext1", italic=True), ""]
    overview += key_values([
        ("folder", "path", style(short_path, fg="text")),
        ("globe", "origin", f"{style(origin_icon(origin), fg='lavender')} "
                            f"{style(origin, fg='sapphire', underline=True) if origin else muted('—')}"),
        ("user", "author", style(repository.get("author") or "—", fg="text")),
        ("tags", "tags", chips(repository.get("tags")) or muted("—")),
    ])
    state_color = STATE_COLORS[status.state]
    print()
    print(panel(overview, title=f"{icon('repo')} {name}{' ' + icons if icons else ''}", title_color="blue",
                color=state_color, width=width, footer=f"{icon('dot')} {STATE_LABELS[status.state]}"))

    if not status.healthy:
        print()
        print(" " + changes_label(status))
        return

    # ---------------------------------------------------------------- git
    tag, tag_time = git.get_latest_tag(path)
    commit_count = git.count_commits(path)
    contributors = git.get_contributors(path)
    upstream = f"{style(status.upstream, fg='subtext1')}  {sync_label(status)}" if status.upstream else sync_label(status)

    print()
    print(" " + section("Git", glyph="branch", width=width - 1))
    for line in key_values([
        ("branch", "branch", branch_label(status)),
        ("arrow", "upstream", upstream or muted("—")),
        ("code", "changes", changes_label(status)),
        ("tag", "release", f"{style(tag, fg='peach', bold=True)} {muted('· ' + relative_time(tag_time))}"
                           if tag else muted("no release yet")),
        ("history", "commits", style(str(commit_count), fg="text")),
        ("users", "contributors", style(str(len(contributors)), fg="text") + (
            muted("  · top: ") + ", ".join(style(n, fg="flamingo") + muted(f" ({c})") for n, c in contributors[:3])
            if contributors else "")),
    ]):
        print("   " + line)

    # ---------------------------------------------------------------- languages
    languages = git.get_languages(path)
    if languages:
        print()
        print(" " + section("Languages", glyph="code", width=width - 1))
        colors = ["overlay1" if lang == "Other" else accent_for(lang) for lang, _ in languages]
        print("   " + gauge(list(zip([r for _, r in languages], colors)), width=min(60, width - 6)))
        legend = [style(icon("dot"), fg=c) + " " + style(lang, fg="text") + muted(f" {ratio * 100:.1f}%")
                  for (lang, ratio), c in zip(languages, colors)]
        print("   " + "   ".join(legend))

    # ---------------------------------------------------------------- commits
    commits = git.get_commits(path, max(0, args.commits))
    if commits:
        print()
        print(" " + section("Recent commits", glyph="commit", width=width - 1))
        when_width = max(visible_len(relative_time(c.timestamp)) for c in commits)
        author_width = min(18, max(visible_len(c.author) for c in commits))
        for commit in commits:
            room = width - 7 - 7 - when_width - author_width - 6
            print("   " + "  ".join([
                style(commit.hash, fg="peach"),
                style(pad(truncate(commit.subject, room), room), fg="text"),
                style(pad(truncate(commit.author, author_width), author_width), fg="flamingo"),
                muted(pad(relative_time(commit.timestamp), when_width, "right")),
            ]))

    if readme:
        print()
        print(" " + muted(f"{icon('book')} {readme}  ·  {plural(status.stashes, 'stash', 'stashes')}"))
    print()
