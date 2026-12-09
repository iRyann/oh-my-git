import os

from omg.core.command import Command
from omg.core.exceptions import OmgException
from omg.core.tui.colors import blue, green, red
from omg.core.tui.components import LOG


class RenameCommand(Command):
    name = "rename"
    icon = "rename"
    group = "repositories"
    order = 60
    help = "Rename an alias and/or a directory"
    description = "omg rename allows you to rename a repository alias and/or its directory on the file system."
    repo_args = "one"

    def configure(self, parser):
        parser.add_argument("target_alias", metavar="REPO", help="alias of the repository to rename")
        parser.add_argument("new_name", help="new alias or directory name")
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("-d", "--directory", action="store_true", help="rename the directory on the file system only")
        mode.add_argument("-f", "--full", action="store_true", help="rename both the alias and the directory")

    def run(self, ctx, args):
        alias, repository = ctx.repository(args.target_alias)
        rename_alias = not args.directory
        rename_directory = args.directory or args.full
        if rename_alias and args.new_name in ctx.repos.get_repositories():
            raise OmgException(f"A repository already exists with the alias '{args.new_name}'")
        if rename_directory and (os.sep in args.new_name or args.new_name in ("", ".", "..")):
            raise OmgException(f"'{args.new_name}' is not a valid directory name")

        new_path = None
        if rename_directory:
            if not os.path.isdir(repository["path"]):
                raise OmgException(f"{repository['path']} does not exist")
            new_path = os.path.join(os.path.dirname(repository["path"]), args.new_name)
            if os.path.exists(new_path):
                raise OmgException(f"A directory already exists at '{new_path}'")
            os.rename(repository["path"], new_path)
            ctx.repos.update_repository(alias, {"path": new_path})
        if rename_alias:
            ctx.repos.rename_repository(alias, args.new_name)
        ctx.repos.save_repositories()

        if rename_alias and rename_directory:
            LOG(f"Renamed repository '{red(alias)}' to '{green(args.new_name)}' and directory to '{green(new_path)}'")
        elif rename_alias:
            LOG(f"Renamed repository '{red(alias)}' to '{green(args.new_name)}'")
        else:
            LOG(f"Renamed directory of '{blue(alias)}' to '{green(new_path)}'")


COMMAND = RenameCommand()
