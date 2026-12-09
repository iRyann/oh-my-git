import sys
from typing import List

import omg.core.repositories
from omg.core.exceptions import RepositoryDoesNotExistsException
from omg.core.tui.argparser import OmgArgumentParser
from omg.core.tui.components import LOG_ERROR, REPOSITORY_DOES_NOT_EXIST_MESSAGE, grapheme_count

DESCRIPTION = "decorate a repository with icons"


def entrypoint(argv: List[str]) -> None:
    parser = OmgArgumentParser(
        prog='omg icon',
        description="omg icon allows you to append unicode characters after your repository's alias.\n"
                    "You can copy and paste icons from here : https://www.amp-what.com/",
        epilog="See 'omg --help' to get further help")
    parser.add_argument("repository_proxy", help="select the repository by its alias", nargs="?", type=str, default=".")
    parser.add_argument("--add", help="add a new unicode icon", type=str)
    parser.add_argument("--remove", help="remove an icon", type=str)
    args = parser.parse_args(argv)

    repository = omg.core.repositories.get_repository_from_proxy(args.repository_proxy)
    if not repository:
        raise RepositoryDoesNotExistsException(REPOSITORY_DOES_NOT_EXIST_MESSAGE(args.repository_proxy))

    if args.add:
        # one user-perceived character: accepts composed emojis such as ❤️, 👍🏽 or flags
        if args.add.strip() and grapheme_count(args.add) == 1:
            if args.add not in repository["icons"]:
                repository["icons"].append(args.add)
        else:
            LOG_ERROR(f"The input '{args.add}' is not a valid icon (a single character is expected)")
            sys.exit(1)
    if args.remove:
        if args.remove in repository["icons"]:
            repository["icons"].remove(args.remove)
        else:
            name = omg.core.repositories.get_repository_name(repository)
            LOG_ERROR(f"The icon '{args.remove}' is not one of the repository '{name}'")
            sys.exit(1)

    omg.core.repositories.save_repositories()
