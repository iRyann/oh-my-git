import os
import sys
from typing import List

import omg.core.repositories
from omg.core.tui.argparser import OmgArgumentParser
from omg.core.tui.colors import style, muted
from omg.core.tui.components import (LOG, LOG_ERROR, LOG_WARNING, REPOSITORY_DOES_NOT_EXIST_MESSAGE, ask,
                                     pad, plural, visible_len)
from omg.core.tui.icons import icon

DESCRIPTION = "forget repositories, or delete them from disk"


def _listing(names: List[str], repositories: dict, glyph: str, color: str) -> str:
    home = os.path.expanduser("~")
    width = max(visible_len(name) for name in names)
    lines = []
    for name in names:
        path = repositories[name]["path"]
        path = "~" + path[len(home):] if path.startswith(home) else path
        lines.append(f" {style(glyph, fg=color)} {pad(style(name, fg=color, bold=True), width)}  {muted(path)}")
    return "\n".join(lines)


def entrypoint(argv: List[str]) -> None:
    # init parser
    parser = OmgArgumentParser(
                        prog='omg rm',
                        description='omg rm allows you to remove repositories registered in omg.\n'
                                    'By default, repositories are only removed from the omg register.',
                        epilog="See 'omg --help' to get further help")

    # add arguments
    parser.add_argument("repositories_names", help="remove repositories by name", type=str, nargs="*", default=None)
    parser.add_argument("-H", "--hard", help="remove repositories from your file system", action="store_true")
    parser.add_argument("-p", "--path", help="remove the repositories located in a path and its sub directories", type=str)
    parser.add_argument("-a", "--author", help="remove the repositories from a certain author", type=str)
    parser.add_argument("-t", "--tags", help="remove the repositories having at least one of these tags", nargs="*", type=str)
    parser.add_argument("-m", "--missing", help="forget the repositories that are no longer on disk",
                        action="store_true")
    parser.add_argument("-y", "--yes", help="do not ask for confirmation", action="store_true")

    # parse argv
    args = parser.parse_args(argv)

    if not (args.repositories_names or args.path or args.author or args.tags or args.missing):
        parser.error("select repositories by name, --path, --author, --tags or --missing")
    if args.missing and args.hard:
        parser.error("--missing repositories are already gone from the disk: --hard makes no sense")

    # fetch repositories data
    repositories = omg.core.repositories.get_repositories()
    repositories_names = list(repositories.keys())

    # applying filters
    if args.repositories_names:
        for repository_name in args.repositories_names:
            if repository_name not in repositories:
                LOG_ERROR(REPOSITORY_DOES_NOT_EXIST_MESSAGE(repository_name))
                sys.exit(1)
        repositories_names = list(dict.fromkeys(args.repositories_names))

    if args.missing:
        missing = set(omg.core.repositories.missing_repositories())
        repositories_names = [name for name in repositories_names if name in missing]

    if args.tags:
        repositories_names = [name for name in repositories_names
                              if set(repositories[name]["tags"] or []) & set(args.tags)]

    if args.author:
        repositories_names = [name for name in repositories_names if args.author in (repositories[name]["author"] or "")]

    if args.path:
        args.path = os.path.realpath(args.path)
        repositories_names = [name for name in repositories_names
                              if f'{repositories[name]["path"]}{os.sep}'.startswith(f"{args.path}{os.sep}")]

    if not repositories_names:
        LOG_WARNING("There are no repositories matching the filters. Unable to proceed.")
        return

    count = plural(len(repositories_names), "repository", "repositories")

    if args.hard:
        LOG_WARNING(f"{style(count, bold=True)} about to be {style('deleted from the file system', fg='red', bold=True)}")
        print()
        print(_listing(repositories_names, repositories, icon("warning"), "yellow"))
        print()
        try:
            proceed = args.yes or ask("Do you want to proceed ?")
        except (EOFError, KeyboardInterrupt):
            print()
            sys.exit(1)
        if not proceed:
            LOG("Nothing has been removed.")
            sys.exit(0)

    removed_listing = _listing(repositories_names, repositories, icon("minus"), "red")
    if args.hard:
        omg.core.repositories.remove_repositories(repositories_names)
    omg.core.repositories.forget_repositories(repositories_names)
    omg.core.repositories.save_repositories()

    print()
    print(removed_listing)
    print()
    LOG(f'{count} removed {"from your file system" if args.hard else "from omg"}.', level="success")
