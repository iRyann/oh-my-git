import os
import sys

from omg.core.command import Command
from omg.core.selector import Selector
from omg.core.tui.colors import muted, style
from omg.core.tui.components import LOG, LOG_WARNING, ask, pad, plural, visible_len
from omg.core.tui.icons import icon
from omg.commands.list import short_path


def listing(names, repositories, glyph, color) -> str:
    width = max(visible_len(name) for name in names)
    return "\n".join(f" {style(glyph, fg=color)} {pad(style(name, fg=color, bold=True), width)}  "
                     f"{muted(short_path(repositories[name]['path']))}" for name in names)


class RmCommand(Command):
    name = "rm"
    icon = "rm"
    group = "repositories"
    order = 70
    help = "Forget or delete repositories"
    description = ("omg rm removes repositories from the omg register.\n"
                   "With --hard, their directories are deleted too (after confirmation).")
    examples = ["omg rm api", "omg rm --missing", "omg rm tag:archive --hard"]
    repo_args = "many"
    json_capable = True

    def configure(self, parser):
        parser.add_argument("repositories_names", nargs="*", metavar="REPO", help="aliases, globs or filters")
        parser.add_argument("-H", "--hard", action="store_true", help="remove repositories from your file system")
        parser.add_argument("-p", "--path", help="remove the repositories located in a path and its sub directories")
        parser.add_argument("-a", "--author", help="remove the repositories from a certain author")
        parser.add_argument("-t", "--tags", nargs="*", help="remove the repositories having one of these tags")
        parser.add_argument("-m", "--missing", action="store_true", help="forget the repositories no longer on disk")
        parser.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")

    def run(self, ctx, args):
        tokens = list(args.repositories_names)
        tokens += [f"tag:{t}" for t in args.tags or []]
        tokens += [f"path:{args.path}"] if args.path else []
        tokens += [f"author:{args.author}"] if args.author else []
        tokens += ["@missing"] if args.missing else []
        if not tokens:
            self.build_parser().error("select repositories by name, --path, --author, --tags or --missing")
        if args.missing and args.hard:
            self.build_parser().error("--missing repositories are already gone from the disk: --hard makes no sense")
        repositories = ctx.repos.get_repositories()
        names = ctx.select(Selector.parse(tokens), default_all=False)
        self.args = args
        if not names:
            return []
        count = plural(len(names), "repository", "repositories")
        if args.hard:
            LOG_WARNING(f"{style(count, bold=True)} about to be {style('deleted from the file system', fg='red', bold=True)}")
            print()
            print(listing(names, repositories, icon("warning"), "yellow"))
            print()
            try:
                proceed = args.yes or ask("Do you want to proceed ?")
            except (EOFError, KeyboardInterrupt):
                print()
                sys.exit(1)
            if not proceed:
                LOG("Nothing has been removed.")
                sys.exit(0)
        self.removed_listing = listing(names, repositories, icon("minus"), "red")
        removed = [{"alias": n, "path": repositories[n]["path"]} for n in names]
        if args.hard:
            ctx.repos.remove_repositories([n for n in names if os.path.exists(repositories[n]["path"])])
        ctx.repos.forget_repositories(names)
        ctx.repos.save_repositories()
        return removed

    def render(self, ctx, removed):
        if not removed:
            LOG_WARNING("There are no repositories matching the filters. Unable to proceed.")
            return
        print()
        print(self.removed_listing)
        print()
        LOG(f'{plural(len(removed), "repository", "repositories")} removed '
            f'{"from your file system" if self.args.hard else "from omg"}.', level="success")


COMMAND = RmCommand()
