import cmd
import fnmatch
import posixpath
import shlex
import sys

from omg.commands._vfs import BrowseCommand
from omg.commands.cat import show
from omg.commands.open import open_in_editor
from omg.core.exceptions import OmgException
from omg.core.tui.colors import muted, style
from omg.core.tui.components import ask, relative_time, terminal_width
from omg.core.tui.files import listing, tree
from omg.core.tui.icons import icon
from omg.services.vfs import clean

GREP_CONFIRM = 50


class RepositoryShell(cmd.Cmd):
    """A tiny shell over a repository tree: works the same on virtual repositories."""

    intro = ""

    def __init__(self, ctx, alias, source, path="", stdout=None):
        super().__init__(stdout=stdout)
        self.ctx, self.alias, self.source, self.cwd = ctx, alias, source, path
        self.virtual = ctx.repos.get_repository(alias).get("kind") == "virtual"
        self.update_prompt()

    # ------------------------------------------------------------------ helpers
    def update_prompt(self):
        location = "/" + self.cwd
        badge = style(f" {icon('cloud')} ", fg="crust", bg="mauve") if self.virtual else style(f" {icon('repo')} ", fg="crust", bg="blue")
        self.prompt = f"{badge} {style(self.alias, fg='mauve', bold=True)}{muted(':')}{style(location, fg='blue')} {style('❯', fg='green')} "

    def out(self, line=""):
        self.stdout.write(line + "\n")

    def resolve(self, path):
        if not path:
            return self.cwd
        return clean(path if path.startswith("/") else posixpath.join(self.cwd, path))

    def safely(self, function, *args):
        try:
            function(*args)
        except OmgException as error:
            self.out(style(f"{icon('error')} {error.message}", fg="red"))

    def complete_path(self, text, line, begidx, endidx, dirs_only=False):
        word = line[:endidx].split(" ")[-1]
        parent = posixpath.dirname(word)
        try:
            entries = self.source.list(self.resolve(parent))
        except OmgException:
            return []
        typed_dir = word[: len(word) - len(text)]
        result = []
        for entry in entries:
            if dirs_only and not entry.is_dir:
                continue
            candidate = posixpath.join(parent, entry.name) if parent else entry.name
            if candidate.startswith(word):
                result.append(candidate[len(typed_dir):] + ("/" if entry.is_dir else ""))
        return result

    complete_ls = complete_cat = complete_less = complete_tree = complete_open = complete_path

    def complete_cd(self, *args):
        return self.complete_path(*args, dirs_only=True)

    def emptyline(self):
        pass

    def default(self, line):
        self.out(muted(f"unknown command: {line.split()[0]} (type help)"))

    # ------------------------------------------------------------------ commands
    def do_ls(self, arg):
        """ls [PATH]  list a directory"""
        def run():
            path = self.resolve(arg.strip())
            entry = self.source.entry(path)
            if entry is None:
                raise OmgException(f"{path} does not exist")
            for line in listing(self.source.list(path) if entry.is_dir else [entry], min(terminal_width(), 140)):
                self.out(line)
        self.safely(run)

    def do_cd(self, arg):
        """cd [PATH]  change directory (.. and / work)"""
        def run():
            path = self.resolve(arg.strip() or "/")
            entry = self.source.entry(path)
            if entry is None or not entry.is_dir:
                raise OmgException(f"{path or '/'} is not a directory")
            self.cwd = path
            self.update_prompt()
        self.safely(run)

    def do_pwd(self, arg):
        """pwd  print the current directory"""
        self.out("/" + self.cwd)

    def do_cat(self, arg):
        """cat FILE  print a file (downloads only this file)"""
        def run():
            for name in shlex.split(arg):
                path = self.resolve(name)
                self.stdout.flush()
                show(self.source.read(path), posixpath.basename(path))
        self.safely(run)

    def do_less(self, arg):
        """less FILE  page a file"""
        def run():
            import pydoc
            path = self.resolve(arg.strip())
            pydoc.pager(self.source.read(path).decode("utf-8", errors="replace"))
        self.safely(run)

    def do_tree(self, arg):
        """tree [PATH] [-L N]  show the tree (default depth 2)"""
        def run():
            words = shlex.split(arg)
            depth = 2
            if "-L" in words:
                index = words.index("-L")
                depth = int(words[index + 1])
                del words[index:index + 2]
            for line in tree(self.source.list, self.resolve(words[0] if words else ""), depth):
                self.out(line)
        self.safely(run)

    def do_find(self, arg):
        """find PATTERN  find files by name (glob, e.g. *.py); nothing is downloaded"""
        pattern = arg.strip() or "*"
        if not any(c in pattern for c in "*?["):
            pattern = f"*{pattern}*"
        base = self.cwd + "/" if self.cwd else ""
        for path in self.source.all_paths():
            if path.startswith(base) and fnmatch.fnmatch(posixpath.basename(path), pattern):
                self.out(path[len(base):])

    def do_grep(self, arg):
        """grep TEXT [GLOB]  search file contents (downloads the files it reads!)"""
        words = shlex.split(arg)
        if not words:
            return self.out("usage: grep TEXT [GLOB]")
        text, glob = words[0], words[1] if len(words) > 1 else "*"
        base = self.cwd + "/" if self.cwd else ""
        files = [p for p in self.source.all_paths() if p.startswith(base) and fnmatch.fnmatch(posixpath.basename(p), glob)]
        if self.virtual and len(files) > GREP_CONFIRM and not ask(
                f"grep reads {len(files)} files: they will be downloaded. Continue?"):
            return
        needle = text.encode()
        for path in files:
            try:
                data = self.source.read(path)
            except OmgException:
                continue
            if b"\0" in data[:8000]:
                continue
            for number, line in enumerate(data.split(b"\n"), 1):
                if needle in line:
                    shown = line.decode("utf-8", errors="replace").strip()[:200]
                    self.out(f"{style(path[len(base):], fg='mauve')}{muted(':' + str(number) + ':')} {shown}")

    def do_open(self, arg):
        """open FILE  open a read-only copy in your editor"""
        self.safely(lambda: open_in_editor(self.source.read(self.resolve(arg.strip())), self.alias, arg.strip()))

    def do_log(self, arg):
        """log [N]  last commits"""
        count = int(arg) if arg.strip().isdigit() else 10
        commits = self.source.log(count)
        if not commits:
            return self.out(muted("no history available here"))
        for commit in commits:
            self.out(f"{style(commit.hash[:7], fg='yellow')} {commit.subject} {muted('— ' + commit.author + ', ' + relative_time(commit.timestamp))}")

    def do_info(self, arg):
        """info  details of the repository"""
        from omg.modules import run_command
        self.stdout.flush()
        self.safely(run_command, "info", [self.alias], self.ctx)

    def do_materialize(self, arg):
        """materialize [DIR...]  clone for real (sparse: only these directories) and leave the shell"""
        if not self.virtual:
            return self.out(muted("already a real repository"))
        sparse = shlex.split(arg) or ([self.cwd] if self.cwd else [])
        try:
            data = self.ctx.vfs.materialize(self.alias, sparse=sparse)
        except OmgException as error:
            return self.out(style(error.message, fg="red"))
        self.out(style(f"{icon('ok')} {self.alias} is now at {data['path']}", fg="green"))
        return True

    def do_exit(self, arg):
        """exit  leave the shell"""
        return True

    do_quit = do_exit

    def do_EOF(self, arg):
        self.out()
        return True


class ShellCommand(BrowseCommand):
    name = "shell"
    icon = "shell"
    order = 50
    help = "Browse a repository in a mini shell"
    description = ("omg shell opens a prompt inside a repository tree, with completion: ls, cd, pwd,\n"
                   "cat, less, tree, find, grep, open, log, info, materialize, exit.\n"
                   "On a virtual repository only the files you read are downloaded.")
    examples = ["omg shell linux", "omg shell api:src"]

    def configure(self, parser):
        self.add_target(parser)
        parser.add_argument("-c", "--command", action="append", help="run these shell commands and exit")

    def run(self, ctx, args):
        alias, path, source = self.open_target(ctx, args)
        entry = source.entry(path)
        if entry is None or not entry.is_dir:
            path = posixpath.dirname(path) if entry else ""
        shell = RepositoryShell(ctx, alias, source, path)
        if args.command:
            for line in args.command:
                if shell.onecmd(line):
                    break
            return
        if not sys.stdin.isatty():
            shell.prompt = ""
        else:
            shell.out(muted(f"  {alias}: type help for the commands, exit or ctrl-d to leave"))
        try:
            shell.cmdloop()
        except KeyboardInterrupt:
            shell.out()


COMMAND = ShellCommand()
