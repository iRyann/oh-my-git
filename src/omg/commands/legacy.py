import argparse
import os
import shlex
import sys

from omg.core.command import Command
from omg.core.exceptions import OmgException


class LegacyCommand(Command):
    name = "legacy"
    icon = "legacy"
    group = "git"
    order = 60
    help = "Run any git command in a repository"
    description = ("omg legacy executes a git command in one repository.\n"
                   "To run a command in many repositories, see `omg exec`.")
    examples = ['omg legacy -a api "log --oneline -5"']

    def configure(self, parser):
        location = parser.add_mutually_exclusive_group()
        location.add_argument("-a", "--alias", help="select the target repository from its alias")
        location.add_argument("-p", "--path", help="select the target repository from its path")
        parser.add_argument("command", help="the git command to execute (quoted)")
        parser.add_argument("-s", "--silent", action="store_true", help=argparse.SUPPRESS)  # kept for compatibility

    def run(self, ctx, args):
        proxy = args.alias if args.alias is not None else args.path if args.path is not None else os.getcwd()
        path = ctx.repos.check_repository(proxy) or (ctx.repos.get_repository(ctx.repos.resolve(proxy))["path"]
                                                    if ctx.repos.resolve(proxy) else "")
        if not path:
            raise OmgException(f"The repository identified by {proxy} is not found.")
        sys.exit(ctx.git.call(shlex.split(args.command), path))


COMMAND = LegacyCommand()
