import argparse
import shlex
from os import getcwd
from sys import exit
from typing import List

from omg.core.exceptions import RepositoryNotFoundException
from omg.core.git import call
from omg.core.repositories import check_repository
from omg.core.tui.argparser import OmgArgumentParser
from omg.core.tui.components import LOG_ERROR

DESCRIPTION = "run any git command in a repository"


def check_args(args: argparse.Namespace) -> str:
    repository_proxy = args.alias if args.alias is not None else args.path if args.path is not None else getcwd()
    repository_path = check_repository(repository_proxy)
    if repository_path:
        return repository_path
    raise RepositoryNotFoundException(repository_proxy)


def execute(cmd: str, path: str) -> None:
    exit(call(shlex.split(cmd), path))


def entrypoint(argv: List[str]) -> None:
    parser = OmgArgumentParser(
        prog="omg legacy",
        description="omg legacy enables you to execute a git command on a certain repository\n\n"
                    "example:\n  omg legacy -a api \"log --oneline -5\"",
        epilog="See 'omg --help' to get further help",
    )
    location_group = parser.add_mutually_exclusive_group()
    location_group.add_argument("-a", "--alias", help="select the target repository from its alias", type=str)
    location_group.add_argument("-p", "--path", help="select the target repository from its path", type=str)
    parser.add_argument("command", help="the git command to execute (quoted)", type=str)
    parser.add_argument("-s", "--silent", action="store_true", help=argparse.SUPPRESS)  # kept for compatibility

    args = parser.parse_args(argv)

    try:
        execute(args.command, check_args(args))
    except RepositoryNotFoundException as error:
        LOG_ERROR(f"The repository identified by {error.args[0]} is not found.")
        exit(1)
