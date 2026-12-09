import sys

from omg.core.command import Command
from omg.core.exceptions import OmgException


class CommitCommand(Command):
    name = "commit"
    icon = "commit_cmd"
    group = "git"
    order = 50
    help = "Commit in a repository"
    description = ("omg commit allows you to commit changes to a repository referenced by its alias.\n"
                   "Every argument after the alias is given to `git commit` as is.")
    examples = ['omg commit api -am "fix: typo"']
    repo_args = "one"

    def configure(self, parser):
        parser.add_argument("repository_alias", metavar="REPO", help="alias of the target repository")
        parser.add_argument("commit_arguments", nargs="*", help="arguments and options given to git commit")

    def parse(self, argv):
        # only the alias belongs to omg: everything else is for git commit
        args = self.build_parser().parse_args(argv[:1])
        args.commit_arguments = argv[1:]
        return args

    def run(self, ctx, args):
        path = ctx.repos.check_repository(args.repository_alias)
        if not path:
            from omg.core.tui.components import REPOSITORY_DOES_NOT_EXIST_MESSAGE
            raise OmgException(REPOSITORY_DOES_NOT_EXIST_MESSAGE(args.repository_alias))
        sys.exit(ctx.git.call(["commit", *args.commit_arguments], path))


COMMAND = CommitCommand()
