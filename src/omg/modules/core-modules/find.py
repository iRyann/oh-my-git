import os
import time
from typing import List

import omg.core.git
import omg.core.repositories
from omg.core.tui.argparser import OmgArgumentParser
from omg.core.tui.colors import style, muted
from omg.core.tui.components import LOG, LOG_WARNING, plural
from omg.core.tui.icons import icon

DESCRIPTION = "discover git repositories on disk and register them"

SKIPPED_DIRECTORIES = {"node_modules", ".venv", "venv", "__pycache__", ".cache", ".tox", "target", ".git"}


def _walk_repositories(start_path: str) -> List[str]:
    found = []
    for root, directories, files in os.walk(start_path):
        if ".git" in directories or ".git" in files:
            found.append(os.path.realpath(root))
        directories[:] = [d for d in directories if d not in SKIPPED_DIRECTORIES]
    return found


def entrypoint(argv: List[str]) -> None:
    # init parser
    parser = OmgArgumentParser(
                        prog='omg find',
                        description='omg find allows you to find repositories on your system and register them',
                        epilog="See 'omg --help' to get further help")

    # add arguments
    parser.add_argument("start_paths", help="choose the starting paths of the research",
                        nargs="*", type=str, default=["."])
    parser.add_argument("-t", "--tags", help="tags to give to the newly found repositories", nargs="*", type=str)
    parser.add_argument("-q", "--quiet", help="only show the newly registered repositories", action="store_true")

    # parse argv
    args = parser.parse_args(argv)
    started = time.perf_counter()

    for start_path in args.start_paths:
        if not os.path.isdir(start_path):
            LOG_WARNING(f"'{start_path}' is not a directory, skipping it")

    # search repositories
    found_repositories = []
    for start_path in args.start_paths:
        if os.path.isdir(start_path):
            found_repositories += _walk_repositories(start_path)
    found_repositories = list(dict.fromkeys(found_repositories))

    repositories = omg.core.repositories.get_repositories()
    known_paths = {repository["path"]: name for name, repository in repositories.items()}
    new_paths = [path for path in found_repositories if path not in known_paths]
    taken_names = set(repositories.keys())

    # actually registering the new repositories, with available aliases
    new_aliases = []
    for path in new_paths:
        original_alias = alias = os.path.basename(path)
        counter = 1
        while alias in taken_names:
            alias = f"{original_alias}{counter}"
            counter += 1
        taken_names.add(alias)
        new_aliases.append(alias)
        omg.core.repositories.add_repository(alias, {
            "path": path,
            "tags": list(args.tags) if args.tags else None,
            "icons": [],
            "author": omg.core.git.get_author(path),
            "origin": omg.core.git.get_origin(path),
        })

    omg.core.repositories.save_repositories()

    home = os.path.expanduser("~")
    short = lambda p: "~" + p[len(home):] if p.startswith(home) else p

    print()
    if not args.quiet:
        for path in found_repositories:
            if path in known_paths:
                print(f" {style(icon('dot_empty'), fg='overlay0')} {muted(short(path))} "
                      f"{style('known as', fg='overlay0')} {style(known_paths[path], fg='subtext1')}")
    for path, alias in zip(new_paths, new_aliases):
        print(f" {style(icon('plus'), fg='green')} {style(short(path), fg='text')} "
              f"{muted('as')} {style(alias, fg='green', bold=True)}")
    if found_repositories:
        print()

    elapsed = (time.perf_counter() - started) * 1000
    LOG(f"Found {style(plural(len(found_repositories), 'repository', 'repositories'), fg='mauve', bold=True)}, "
        f"{style(str(len(new_paths)) + ' new', fg='green', bold=True)} "
        f"{muted(f'in {elapsed:.0f}ms')}", level="success" if new_paths else "info")
