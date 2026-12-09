import os
import time
from typing import List

from omg.core.command import Command
from omg.core.tui.colors import muted, style
from omg.core.tui.components import LOG, LOG_WARNING, plural
from omg.core.tui.icons import icon
from omg.commands.list import short_path

SKIPPED_DIRECTORIES = {"node_modules", ".venv", "venv", "__pycache__", ".cache", ".tox", "target", ".git"}


def walk_repositories(start_path: str) -> List[str]:
    found = []
    for root, directories, files in os.walk(start_path):
        if ".git" in directories or ".git" in files:
            found.append(os.path.realpath(root))
        directories[:] = [d for d in directories if d not in SKIPPED_DIRECTORIES]
    return found


def register(ctx, alias: str, path: str, tags=None, origin=None, profile=None) -> dict:
    """Register a repository, assign its profile (rules) and notify hooks."""
    data = ctx.repos.add_repository(alias, {
        "path": path, "tags": list(tags or []), "icons": [],
        "author": ctx.git.get_author(path), "origin": origin if origin is not None else ctx.git.get_origin(path),
    })
    assigned = ctx.profiles.assign(alias, data, explicit=profile)
    ctx.emit("post_register", alias=alias, path=path, profile=assigned)
    return data


class FindCommand(Command):
    name = "find"
    icon = "find"
    group = "repositories"
    order = 30
    help = "Discover repositories on disk"
    description = ("omg find walks directories, registers the git repositories it finds and gives them\n"
                   "a profile when one of your profile rules matches (see `omg profile`).")
    examples = ["omg find ~/code", "omg find . -t work --dry-run"]
    json_capable = True

    def configure(self, parser):
        parser.add_argument("start_paths", nargs="*", default=["."], help="where to search (default: .)")
        parser.add_argument("-t", "--tags", nargs="*", help="tags given to the newly found repositories")
        parser.add_argument("-q", "--quiet", action="store_true", help="only show the newly registered repositories")
        parser.add_argument("-n", "--dry-run", action="store_true", help="show what would be registered")
        parser.add_argument("--no-nested", action="store_true", help="ignore repositories inside other repositories (submodules...)")

    def run(self, ctx, args):
        started = time.perf_counter()
        for start_path in args.start_paths:
            if not os.path.isdir(start_path):
                LOG_WARNING(f"'{start_path}' is not a directory, skipping it")
        found = []
        for start_path in args.start_paths:
            if os.path.isdir(start_path):
                found += walk_repositories(start_path)
        found = list(dict.fromkeys(found))
        if args.no_nested:
            found = [p for p in found if not any(p != o and p.startswith(o + os.sep) for o in found)]

        repositories = ctx.repos.get_repositories()
        known = {repository["path"]: name for name, repository in repositories.items()}
        new_paths = [path for path in found if path not in known]
        taken = set(repositories)
        new = []
        for path in new_paths:
            original = alias = os.path.basename(path)
            counter = 1
            while alias in taken:
                alias, counter = f"{original}{counter}", counter + 1
            taken.add(alias)
            new.append({"alias": alias, "path": path})
            if not args.dry_run:
                data = register(ctx, alias, path, tags=args.tags)
                new[-1]["profile"] = data.get("profile")
        if not args.dry_run:
            ctx.repos.save_repositories()
        self.args = args
        self.elapsed = time.perf_counter() - started
        return {"found": found, "known": {p: known[p] for p in found if p in known}, "new": new}

    def render(self, ctx, result):
        print()
        if not self.args.quiet:
            for path, alias in result["known"].items():
                print(f" {style(icon('dot_empty'), fg='overlay0')} {muted(short_path(path))} "
                      f"{style('known as', fg='overlay0')} {style(alias, fg='subtext1')}")
        for entry in result["new"]:
            profile = f" {style(icon('id') + ' ' + entry['profile'], fg='pink')}" if entry.get("profile") else ""
            print(f" {style(icon('plus'), fg='green')} {style(short_path(entry['path']), fg='text')} "
                  f"{muted('as')} {style(entry['alias'], fg='green', bold=True)}{profile}")
        if result["found"]:
            print()
        verb = "would be registered" if self.args.dry_run else "new"
        LOG(f"Found {style(plural(len(result['found']), 'repository', 'repositories'), fg='mauve', bold=True)}, "
            f"{style(str(len(result['new'])) + ' ' + verb, fg='green', bold=True)} "
            f"{muted(f'in {self.elapsed * 1000:.0f}ms')}", level="success" if result["new"] else "info")


COMMAND = FindCommand()
