from omg.commands._vfs import BrowseCommand
from omg.core.tui.colors import style
from omg.core.tui.components import LOG


class MaterializeCommand(BrowseCommand):
    name = "materialize"
    icon = "box"
    order = 60
    help = "Make a virtual repository real"
    description = ("omg materialize clones a virtual repository for real (blobless: history without old\n"
                   "file contents). With --sparse, only the given directories are checked out, and more\n"
                   "can be added later with `omg cd repo/dir`.")
    examples = ["omg materialize linux --sparse drivers/gpu Documentation", "omg materialize api --path ~/work/api"]
    json_capable = True

    def configure(self, parser):
        parser.add_argument("target", metavar="REPO", help="a virtual repository")
        parser.add_argument("--sparse", nargs="+", metavar="DIR", default=[], help="only check out these directories")
        parser.add_argument("-p", "--path", help="destination (default: like omg clone)")
        parser.add_argument("--keep-cache", action="store_true", help="keep the virtual cache")

    def complete(self, ctx, words, current):
        if words:
            return []
        return [a for a, r in ctx.repos.get_repositories().items() if r.get("kind") == "virtual"]

    def run(self, ctx, args):
        data = ctx.vfs.materialize(args.target, sparse=args.sparse, destination=args.path, keep_cache=args.keep_cache,
                                   quiet_stdout=ctx.json)
        return {"alias": args.target, **data}

    def render(self, ctx, result):
        LOG(f"{style(result['alias'], fg='blue', bold=True)} is now at {result['path']}", level="success")


COMMAND = MaterializeCommand()
