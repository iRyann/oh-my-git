import os
import subprocess
import sys

from omg.core.command import Command
from omg.core.exceptions import OmgException
from omg.core.tui.colors import muted, style
from omg.core.tui.components import LOG, LOG_WARNING, ask
from omg.core.tui.icons import icon
from omg.core.tui.picker import pick


def picker_items(ctx):
    items = []
    for alias, repository in sorted(ctx.repos.get_repositories().items()):
        glyph = icon("cloud") if repository.get("kind") == "virtual" else icon("repo")
        tags = " ".join(f"#{t}" for t in repository.get("tags", []))
        items.append((alias, f"{style(glyph, fg='lavender')} {style(alias, fg='blue', bold=True)}  "
                             f"{muted(repository['path'])}  {style(tags, fg='teal')}"))
    return items


class CdCommand(Command):
    name = "cd"
    icon = "cd"
    group = "workspace"
    order = 10
    help = "Jump into a repository"
    description = ("omg cd moves your shell into a repository (or one of its sub directories).\n"
                   "Without argument, pick a repository interactively (fzf if installed).\n\n"
                   "With the shell integration (`eval \"$(omg init zsh)\"`), the current shell changes\n"
                   "directory. Without it, a new shell is opened in the repository.\n\n"
                   "Sparse repositories get the requested directory checked out on the fly, and\n"
                   "virtual repositories are materialized first (after confirmation).")
    examples = ["omg cd", "omg cd api", "omg cd api/src/components"]
    repo_args = "one"

    def configure(self, parser):
        parser.add_argument("target", nargs="?", metavar="REPO[/SUBDIR]", help="alias, optionally followed by a sub directory")
        parser.add_argument("--print", dest="print_path", action="store_true",
                            help="print the path instead of opening a shell (used by the shell integration)")

    def run(self, ctx, args):
        target = args.target
        if not target:
            target = pick(picker_items(ctx), prompt="cd")
            if not target:
                raise SystemExit(1)
        alias, _, subdir = target.partition("/")
        if alias not in ctx.repos.get_repositories():
            resolved = ctx.repos.resolve(target)
            if resolved is None:
                # maybe a fuzzy name: let the user pick among the matches
                from omg.core.tui.picker import filter_items
                matches = filter_items(alias, picker_items(ctx))
                if len(matches) == 1:
                    alias = matches[0][0]
                elif matches and sys.stdin.isatty():
                    alias = pick(matches, prompt="cd", query=alias) or ""
                if alias not in ctx.repos.get_repositories():
                    from omg.core.tui.components import REPOSITORY_DOES_NOT_EXIST_MESSAGE
                    raise OmgException(REPOSITORY_DOES_NOT_EXIST_MESSAGE(target))
            else:
                alias, subdir = resolved, ""
        repository = ctx.repos.get_repository(alias)

        if repository.get("kind") == "virtual":
            if not sys.stdin.isatty() or not ask(f"{alias} is virtual: materialize it (sparse checkout{' of ' + subdir if subdir else ''}) to cd into it?",
                                                 default_yes=True):
                raise OmgException(f"{alias} is a virtual repository: browse it with 'omg shell {alias}' "
                                   f"or materialize it with 'omg materialize {alias}'")
            ctx.vfs.materialize(alias, sparse=[subdir] if subdir else [], quiet_stdout=True)
            repository = ctx.repos.get_repository(alias)

        path = repository["path"]
        if subdir:
            path = os.path.join(path, subdir)
            if not os.path.isdir(path):
                self.lazy_checkout(ctx, repository["path"], subdir)
            if not os.path.isdir(path):
                raise OmgException(f"'{subdir}' does not exist in {alias}")
        return path

    @staticmethod
    def lazy_checkout(ctx, root: str, subdir: str) -> None:
        """In a sparse checkout, add the requested directory to the cone."""
        code, out, _ = ctx.git.run(["config", "--bool", "core.sparseCheckout"], root)
        if out.strip() != "true":
            return
        code, _, err = ctx.git.run(["sparse-checkout", "add", subdir], root, timeout=600)
        if code == 0:
            LOG(f"{icon('fetch')} checked out {style(subdir, fg='peach')} on the fly", level="info")

    def render(self, ctx, path):
        if path is None:
            return
        if self.print_mode:
            print(path)
            return
        shell = ctx.config.get_config("prefered-shell") or os.environ.get("SHELL", "/bin/sh")
        LOG_WARNING(f"Opening a new shell in {style(path, fg='text')} "
                    f"{muted('(exit to come back; `eval \"$(omg init <shell>)\"` makes omg cd change the current shell)')}")
        subprocess.run([shell], cwd=path)

    def execute(self, ctx, argv):
        import contextlib
        args = self.parse(argv)
        self.print_mode = args.print_path or os.environ.get("OMG_SHELL_INTEGRATION") == "1"
        if self.print_mode:
            # stdout is captured by the shell: only the path may go there
            with contextlib.redirect_stdout(sys.stderr):
                path = self.run(ctx, args)
        else:
            path = self.run(ctx, args)
        self.render(ctx, path)
        return path


COMMAND = CdCommand()
