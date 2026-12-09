"""Shared bits of the commands that browse repositories (ls, cat, tree, open, shell)."""
from omg.core.command import Command
from omg.services.vfs import complete_target, split_target


class BrowseCommand(Command):
    group = "virtual"
    target_help = "alias[:path] (default: the current repository)"

    def add_target(self, parser, required=False):
        parser.add_argument("target", nargs=None if required else "?", metavar="REPO[:PATH]", help=self.target_help)
        parser.add_argument("--backend", choices=["git", "api"],
                            help="git: partial clone (default) | api: GitHub/GitLab REST API")

    def open_target(self, ctx, args):
        alias, path = split_target(ctx, args.target)
        return alias, path, ctx.vfs.source(alias, args.backend)

    def complete(self, ctx, words, current):
        positionals = [w for w in words if not w.startswith("-")]
        if positionals:
            return []
        return complete_target(ctx, current)
