import os
import time
from typing import List

import omg.core.git as git
from omg.core.exceptions import PathDoesNotExistException, RepositoryDoesNotExistsException
from omg.core.repositories import check_repository, get_repositories, get_repository
from omg.core.tui.argparser import OmgArgumentParser
from omg.core.tui.colors import style, muted
from omg.core.tui.components import (LOG_WARNING, REPOSITORY_DOES_NOT_EXIST_MESSAGE, pad, plural,
                                     truncate, terminal_width, visible_len)
from omg.core.tui.icons import icon

DESCRIPTION = "pull repositories selected by alias, tag or path"


def _line(name_width: int, name: str, glyph: str, color: str, message: str) -> str:
    return f" {style(glyph, fg=color)} {pad(style(name, fg='blue', bold=True), name_width)}  {message}"


def entrypoint(argv: List[str]) -> None:
    # init parser
    parser = OmgArgumentParser(
                        prog='omg pull',
                        description='omg pull fetches and integrates changes, for a specific set of repositories,\n'
                                    'from their respective upstreams (fast-forward only by default).',
                        epilog="See 'omg --help' to get further help")

    # add arguments
    parser.add_argument("repositories_aliases", help="select repositories by their aliases",
                        type=str, nargs="*", default=None)
    parser.add_argument("-t", "--tags", help="select repositories having at least one of these tags",
                        type=str, nargs="*", default=None)
    parser.add_argument("-p", "--path", help="select repositories within a path", type=str, default=None)
    parser.add_argument("-A", "--all", help="select all repositories (default when nothing is selected)",
                        action="store_true")
    parser.add_argument("-r", "--rebase", help="rebase local commits instead of fast-forward only",
                        action="store_true")

    # parse argv
    args = parser.parse_args(argv)
    repositories = get_repositories()

    if args.all and (args.tags or args.path or args.repositories_aliases):
        parser.error("--all can not be combined with aliases, --tags or --path")

    # alias mode
    if args.repositories_aliases:
        for repository_alias in args.repositories_aliases:
            if repository_alias not in repositories or not check_repository(repository_alias):
                raise RepositoryDoesNotExistsException(REPOSITORY_DOES_NOT_EXIST_MESSAGE(repository_alias))
        repositories_to_pull = list(dict.fromkeys(args.repositories_aliases))
    else:
        repositories_to_pull = list(repositories.keys())

    # filter mode
    if args.path:
        args.path = os.path.realpath(args.path)
        if not os.path.exists(args.path):
            raise PathDoesNotExistException(args.path)
        repositories_to_pull = [alias for alias in repositories_to_pull
                                if f'{get_repository(alias)["path"]}{os.sep}'.startswith(f"{args.path}{os.sep}")]

    if args.tags:
        repositories_to_pull = [alias for alias in repositories_to_pull
                                if set(get_repository(alias)["tags"] or []) & set(args.tags)]

    if not repositories_to_pull:
        LOG_WARNING("There are no repositories matching the filters.")
        return

    started = time.perf_counter()
    name_width = max(visible_len(alias) for alias in repositories_to_pull)
    message_room = max(20, terminal_width() - name_width - 8)
    counts = {"updated": 0, "uptodate": 0, "skipped": 0, "failed": 0}
    pull_args = ["pull", "--rebase"] if args.rebase else ["pull", "--ff-only"]

    print()
    for alias in sorted(repositories_to_pull, key=str.lower):
        path = get_repository(alias)["path"]
        if not os.path.isdir(path):
            counts["failed"] += 1
            print(_line(name_width, alias, icon("error"), "red", style("not found on disk", fg="red", italic=True)))
            continue

        if git.run(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], path)[0] != 0:
            counts["skipped"] += 1
            print(_line(name_width, alias, icon("dot_empty"), "overlay0",
                        style("skipped · no upstream branch", fg="overlay1", italic=True)))
            continue

        before = git.get_head(path)
        code, out, err = git.run(pull_args, path, timeout=300)
        after = git.get_head(path)

        if code != 0:
            counts["failed"] += 1
            lines = [l.strip() for l in (err or out).splitlines() if l.strip()]
            reason = next((l for l in lines if l.lower().startswith(("fatal", "error"))),
                          lines[-1] if lines else "git pull failed")
            print(_line(name_width, alias, icon("error"), "red", style(truncate(reason, message_room), fg="red")))
        elif before != after and before:
            counts["updated"] += 1
            new_commits = git.count_commits(path, f"{before}..{after}")
            print(_line(name_width, alias, icon("pull"), "sky",
                        style(f"⇣ {plural(new_commits, 'new commit')}", fg="sky") +
                        muted(f"  {before[:7]} → {after[:7]}")))
        else:
            counts["uptodate"] += 1
            print(_line(name_width, alias, icon("ok"), "green", muted("already up to date")))

    elapsed = time.perf_counter() - started
    print()
    summary = [style(f"{icon('bolt')} {plural(len(repositories_to_pull), 'repository', 'repositories')}", fg="mauve", bold=True)]
    if counts["updated"]:
        summary.append(style(f"{counts['updated']} updated", fg="sky"))
    if counts["uptodate"]:
        summary.append(style(f"{counts['uptodate']} up to date", fg="green"))
    if counts["skipped"]:
        summary.append(style(f"{counts['skipped']} skipped", fg="overlay1"))
    if counts["failed"]:
        summary.append(style(f"{counts['failed']} failed", fg="red"))
    summary.append(muted(f"in {elapsed:.1f}s"))
    print(" " + muted("  ·  ").join(summary))
    if counts["failed"]:
        raise SystemExit(1)
