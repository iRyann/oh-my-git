from omg.core.command import Command
from omg.core.exceptions import OmgException
from omg.core.tui.colors import blue, green, red, yellow
from omg.core.tui.components import LOG, LOG_WARNING


class TagCommand(Command):
    name = "tag"
    icon = "tag_cmd"
    group = "repositories"
    order = 40
    help = "Add / remove tags"
    description = "omg tag allows you to add or remove tags on repositories."
    examples = ["omg tag api --add work backend", "omg tag 'api-*' --remove legacy"]
    repo_args = "one"

    def configure(self, parser):
        parser.add_argument("repository_alias", metavar="REPO", help="alias, path or glob of the target repositories")
        parser.add_argument("--add", nargs="+", help="add tags to the repository")
        parser.add_argument("--remove", nargs="+", help="remove tags from the repository")

    def run(self, ctx, args):
        if not args.add and not args.remove:
            raise OmgException("You must specify at least one of --add or --remove")
        if any(c in args.repository_alias for c in "*?["):
            from omg.core.selector import Selector
            aliases = ctx.select(Selector.parse([args.repository_alias]))
        else:
            aliases = [ctx.repository(args.repository_alias)[0]]
        for alias in aliases:
            repository = ctx.repos.get_repository(alias)
            for tag in args.add or []:
                if tag not in repository["tags"]:
                    repository["tags"].append(tag)
                    LOG(f"Added tag '{green(tag)}' to '{blue(alias)}'")
                else:
                    LOG_WARNING(f"Tag '{yellow(tag)}' already exists on '{blue(alias)}'")
            for tag in args.remove or []:
                if tag in repository["tags"]:
                    repository["tags"].remove(tag)
                    LOG(f"Removed tag '{red(tag)}' from '{blue(alias)}'")
                else:
                    LOG_WARNING(f"Tag '{yellow(tag)}' does not exist on '{blue(alias)}'")
        ctx.repos.save_repositories()


COMMAND = TagCommand()
