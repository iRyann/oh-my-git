import shlex
import subprocess

from omg.core.command import Command
from omg.core.exceptions import OmgException


class EditCommand(Command):
    name = "edit"
    icon = "edit"
    group = "workspace"
    order = 20
    help = "Open a repository in your editor"
    description = "omg edit opens a repository in your preferred editor (see `omg config prefered-editor`)."
    repo_args = "one"

    def configure(self, parser):
        parser.add_argument("repository_alias", nargs="?", default=".", metavar="REPO", help="alias or path (default: here)")

    def run(self, ctx, args):
        alias, repository = ctx.repository(args.repository_alias)
        if repository.get("kind") == "virtual":
            raise OmgException(f"{alias} is virtual: use 'omg open {alias}:<file>' or 'omg materialize {alias}'")
        editor = ctx.config.get_config("prefered-editor") or "vi"
        try:
            subprocess.run(shlex.split(editor) + ["."], cwd=repository["path"])
        except FileNotFoundError:
            raise OmgException(f"Editor '{editor}' not found. Change it with 'omg config prefered-editor <command>'")


COMMAND = EditCommand()
