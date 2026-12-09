import os
import shutil
import subprocess
import sys

from omg.commands._vfs import BrowseCommand
from omg.core.exceptions import OmgException
from omg.core.tui.files import human_size, is_binary


def show(data: bytes, name: str, plain: bool = False) -> None:
    """Print a file: through bat (if installed and on a terminal), else raw."""
    if is_binary(data):
        print(f"{name}: binary file ({human_size(len(data))})", file=sys.stderr)
        return
    bat = shutil.which("bat") or shutil.which("batcat")
    if bat and not plain and sys.stdout.isatty():
        subprocess.run([bat, "--paging=never", "--style=plain,header", "--file-name", name], input=data)
        return
    sys.stdout.flush()
    sys.stdout.buffer.write(data)
    if data and not data.endswith(b"\n"):
        sys.stdout.buffer.write(b"\n")
    sys.stdout.flush()


class CatCommand(BrowseCommand):
    name = "cat"
    icon = "file"
    order = 20
    help = "Print a file (fetches only that one)"
    description = ("omg cat prints a file from the committed tree. In a virtual repository only this\n"
                   "file is downloaded (and cached). With bat installed, it is highlighted.")
    examples = ["omg cat linux:README", "omg cat api:src/main.py --plain | grep TODO"]

    def configure(self, parser):
        self.add_target(parser, required=True)
        parser.add_argument("--plain", action="store_true", help="no highlighting")

    def run(self, ctx, args):
        alias, path, source = self.open_target(ctx, args)
        if not path:
            raise OmgException(f"give a file: omg cat {alias}:<path>")
        self.plain = args.plain
        return {"alias": alias, "path": path, "data": source.read(path)}

    def render(self, ctx, result):
        show(result["data"], os.path.basename(result["path"]), self.plain)


COMMAND = CatCommand()
