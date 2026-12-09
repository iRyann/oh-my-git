from omg.commands._vfs import BrowseCommand
from omg.core.exceptions import OmgException
from omg.core.tui.colors import muted, style
from omg.core.tui.components import terminal_width
from omg.core.tui.files import human_size, listing


class LsCommand(BrowseCommand):
    name = "ls"
    icon = "folder"
    order = 10
    help = "List files, even of a virtual repository"
    description = ("omg ls lists a directory of a repository from its committed tree. For a virtual\n"
                   "repository nothing is downloaded: the tree is already local.")
    examples = ["omg ls linux", "omg ls linux:drivers/gpu", "omg ls api:src -l"]
    json_capable = True

    def configure(self, parser):
        self.add_target(parser)
        parser.add_argument("-l", "--long", action="store_true", help="one entry per line, with its kind and object id")

    def run(self, ctx, args):
        alias, path, source = self.open_target(ctx, args)
        entry = source.entry(path)
        if entry is None:
            raise OmgException(f"{alias}:{path} does not exist")
        entries = source.list(path) if entry.is_dir else [entry]
        self.long = args.long
        return {"alias": alias, "path": path, "entries": entries}

    def render(self, ctx, result):
        header = style(result["alias"], fg="mauve", bold=True) + muted(":" + (result["path"] or "/"))
        print(" " + header)
        if self.long:
            from omg.core.tui.files import entry_label
            for entry in result["entries"]:
                print(f"  {muted(entry.mode or '      ')} {muted(entry.sha[:8])}  {entry_label(entry)}")
        else:
            for line in listing(result["entries"], min(terminal_width(), 140)):
                print(line)


COMMAND = LsCommand()
