import os
import sys
from typing import List

import omg.core.repositories
from omg.core.exceptions import RepositoryDoesNotExistsException
from omg.core.tui.argparser import OmgArgumentParser
from omg.core.tui.colors import blue, green, red
from omg.core.tui.components import LOG, LOG_ERROR, REPOSITORY_DOES_NOT_EXIST_MESSAGE

DESCRIPTION = "rename an alias and/or a directory"


def entrypoint(argv: List[str]) -> None:
    parser = OmgArgumentParser(
        prog='omg rename',
        description='omg rename allows you to rename a repository alias and/or its directory on the file system.',
        epilog="See 'omg --help' to get further help")
    parser.add_argument("target_alias", help="alias of the repository to rename", type=str)
    parser.add_argument("new_name", help="new alias or directory name", type=str)
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("-d", "--directory", help="rename the directory on the file system only", action="store_true")
    mode_group.add_argument("-f", "--full", help="rename both the alias and the directory", action="store_true")
    args = parser.parse_args(argv)

    if not omg.core.repositories.check_repository(args.target_alias):
        raise RepositoryDoesNotExistsException(REPOSITORY_DOES_NOT_EXIST_MESSAGE(args.target_alias))

    rename_alias = not args.directory  # default or --full
    rename_directory = args.directory or args.full

    if rename_alias and args.new_name in omg.core.repositories.get_repositories():
        LOG_ERROR(f"A repository already exists with the alias '{args.new_name}'")
        sys.exit(1)
    if rename_directory and (os.sep in args.new_name or args.new_name in ("", ".", "..")):
        LOG_ERROR(f"'{args.new_name}' is not a valid directory name")
        sys.exit(1)

    new_path = None
    if rename_directory:
        repository_path = omg.core.repositories.get_repository(args.target_alias)["path"]
        new_path = os.path.join(os.path.dirname(repository_path), args.new_name)
        if os.path.exists(new_path):
            LOG_ERROR(f"A directory already exists at '{new_path}'")
            sys.exit(1)
        os.rename(repository_path, new_path)
        omg.core.repositories.update_repository(args.target_alias, {"path": new_path})

    if rename_alias:
        omg.core.repositories.rename_repository(args.target_alias, args.new_name)

    omg.core.repositories.save_repositories()

    if rename_alias and rename_directory:
        LOG(f"Renamed repository '{red(args.target_alias)}' to '{green(args.new_name)}' and directory to '{green(new_path)}'")
    elif rename_alias:
        LOG(f"Renamed repository '{red(args.target_alias)}' to '{green(args.new_name)}'")
    else:
        LOG(f"Renamed directory of '{blue(args.target_alias)}' to '{green(new_path)}'")
