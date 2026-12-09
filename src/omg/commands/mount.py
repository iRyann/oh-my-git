import os

from omg.core.command import Command
from omg.core.exceptions import OmgException
from omg.core.selector import add_selector_arguments
from omg.core.tui.components import LOG, plural


class MountCommand(Command):
    name = "mount"
    icon = "plug"
    group = "virtual"
    order = 70
    help = "Mount repositories as a read-only filesystem"
    description = ("omg mount exposes repositories (virtual ones included) as a read-only filesystem:\n"
                   "every tool (rg, fzf, your editor) can browse them, and a virtual repository only\n"
                   "downloads the files that are read. Needs FUSE (macFUSE on macOS) and\n"
                   "`pip install 'omg[fuse]'`. Stop with ctrl-c or `umount <mountpoint>`.")
    examples = ["omg mount ~/omg-fs", "omg mount ~/linux linux", "omg mount ~/work-fs tag:work --background"]
    repo_args = "many"

    def configure(self, parser):
        parser.add_argument("mountpoint", help="an empty directory")
        add_selector_arguments(parser)
        parser.add_argument("--backend", choices=["git", "api"], help="where contents come from (default: git)")
        parser.add_argument("--background", action="store_true", help="do not stay in the foreground")

    def run(self, ctx, args):
        try:
            try:
                import mfusepy as fuse  # maintained fork of fusepy (libfuse 2 and 3)
            except ImportError:
                import fuse  # fusepy
        except (ImportError, OSError) as error:
            raise OmgException(f"FUSE is not available ({error}). Install it: pip install 'omg[fuse]' "
                               "(and macFUSE on macOS, fuse3 on Linux)")
        from omg.services.fusefs import RepositoryFS
        mountpoint = os.path.abspath(os.path.expanduser(args.mountpoint))
        os.makedirs(mountpoint, exist_ok=True)
        if os.listdir(mountpoint):
            raise OmgException(f"{mountpoint} is not empty")
        aliases = ctx.select(args)
        if not aliases:
            raise OmgException("no repository to mount")
        explicit_single = len(args.targets or []) == 1 and len(aliases) == 1 and ":" not in args.targets[0]

        class Operations(RepositoryFS, fuse.Operations):
            pass

        operations = Operations(ctx, aliases, single=explicit_single, backend=args.backend)
        LOG(f"{plural(len(aliases), 'repository', 'repositories')} mounted on {mountpoint}"
            + ("" if args.background else " (ctrl-c to unmount)"), level="success")
        fuse.FUSE(operations, mountpoint, foreground=not args.background, ro=True, nothreads=False,
                  fsname="omg", subtype="omg")


COMMAND = MountCommand()
