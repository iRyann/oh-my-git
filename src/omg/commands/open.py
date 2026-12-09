import os
import subprocess
import tempfile

import omg.core.config as config
from omg.commands._vfs import BrowseCommand
from omg.core.exceptions import OmgException


def open_in_editor(data: bytes, alias: str, path: str) -> None:
    """Read-only copy in a temporary directory, opened in the editor."""
    directory = tempfile.mkdtemp(prefix=f"omg-{alias}-")
    file_path = os.path.join(directory, os.path.basename(path))
    with open(file_path, "wb") as file:
        file.write(data)
    os.chmod(file_path, 0o444)
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or config.get_config("prefered-editor") or "vi"
    import shlex
    subprocess.call(shlex.split(editor) + [file_path])


class OpenCommand(BrowseCommand):
    name = "open"
    icon = "eye"
    order = 40
    help = "Open a file read-only in your editor"
    examples = ["omg open linux:MAINTAINERS"]

    def configure(self, parser):
        self.add_target(parser, required=True)

    def run(self, ctx, args):
        alias, path, source = self.open_target(ctx, args)
        if not path:
            raise OmgException(f"give a file: omg open {alias}:<path>")
        open_in_editor(source.read(path), alias, path)


COMMAND = OpenCommand()
