import sys
from typing import List

import omg.core.git
import omg.core.repositories
from omg.core.tui.argparser import OmgArgumentParser
from omg.core.tui.components import LOG_ERROR, REPOSITORY_DOES_NOT_EXIST_MESSAGE

DESCRIPTION = "commit in a repository"


def entrypoint(argv: List[str]) -> None:
    parser = OmgArgumentParser(
        prog='omg commit',
        description='omg commit allows you to commit changes to a repository referenced by its alias.\n'
                    'Every argument after the alias is given to `git commit` as is.\n\n'
                    'example:\n  omg commit api -am "fix: typo"',
        epilog="See 'omg --help' to get further help")
    parser.add_argument("repository_alias", help="alias of the target repository", type=str)
    parser.add_argument("commit_arguments", help="arguments and options given to git commit", nargs="*")

    # only the alias is parsed by omg: everything else belongs to git commit
    args = parser.parse_args(argv[:1])
    commit_arguments = argv[1:]

    repository_path = omg.core.repositories.check_repository(args.repository_alias)
    if not repository_path:
        LOG_ERROR(REPOSITORY_DOES_NOT_EXIST_MESSAGE(args.repository_alias))
        sys.exit(1)

    # arguments are passed as a list: no shell, so quotes and spaces are preserved
    sys.exit(omg.core.git.call(["commit", *commit_arguments], repository_path))
