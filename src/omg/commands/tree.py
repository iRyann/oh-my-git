from omg.commands._vfs import BrowseCommand
from omg.core.tui.colors import muted, style
from omg.core.tui.files import tree


class TreeCommand(BrowseCommand):
    name = "tree"
    icon = "folder"
    order = 30
    help = "Show the tree of a repository"
    examples = ["omg tree api", "omg tree linux:drivers -L 1"]

    def configure(self, parser):
        self.add_target(parser)
        parser.add_argument("-L", "--level", type=int, default=2, help="depth (default: 2)")

    def run(self, ctx, args):
        alias, path, source = self.open_target(ctx, args)
        return {"alias": alias, "path": path, "lines": tree(source.list, path, max(1, args.level))}

    def render(self, ctx, result):
        print(" " + style(result["alias"], fg="mauve", bold=True) + muted(":" + (result["path"] or "/")))
        for line in result["lines"]:
            print(" " + line)


COMMAND = TreeCommand()
