from omg.core.command import Command
from omg.core.exceptions import OmgException
from omg.core.tui.components import grapheme_count


class IconCommand(Command):
    name = "icon"
    icon = "icon"
    group = "repositories"
    order = 50
    help = "Decorate a repository with icons"
    description = ("omg icon allows you to append unicode characters after your repository's alias.\n"
                   "You can copy and paste icons from here : https://www.amp-what.com/")
    repo_args = "one"

    def configure(self, parser):
        parser.add_argument("repository_proxy", nargs="?", default=".", metavar="REPO", help="alias or path (default: here)")
        parser.add_argument("--add", help="add a new unicode icon")
        parser.add_argument("--remove", help="remove an icon")

    def run(self, ctx, args):
        alias, repository = ctx.repository(args.repository_proxy)
        if args.add:
            # one user-perceived character: accepts composed emojis such as ❤️, 👍🏽 or flags
            if not (args.add.strip() and grapheme_count(args.add) == 1):
                raise OmgException(f"The input '{args.add}' is not a valid icon (a single character is expected)")
            if args.add not in repository["icons"]:
                repository["icons"].append(args.add)
        if args.remove:
            if args.remove not in repository["icons"]:
                raise OmgException(f"The icon '{args.remove}' is not one of the repository '{alias}'")
            repository["icons"].remove(args.remove)
        ctx.repos.save_repositories()


COMMAND = IconCommand()
