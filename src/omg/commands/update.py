import re

from omg.core.command import Command
from omg.core.exceptions import OmgException
from omg.core.tui.colors import muted, style
from omg.core.tui.components import LOG


def version_key(tag: str):
    return [int(n) if n.isdigit() else n for n in re.split(r"(\d+)", tag)]


class UpdateCommand(Command):
    name = "update"
    icon = "upload"
    group = "git"
    order = 15
    help = "Check out the latest release (tag)"
    description = ("omg update fetches the tags of a repository and checks out the latest release:\n"
                   "handy for tools you only consume (dotfiles, plugins, vendored projects). It refuses\n"
                   "to touch a repository with local changes. Use `--branch` to return to a branch.")
    examples = ["omg update nvim-config", "omg update tool --tag v2.1.0", "omg update tool --branch main"]
    repo_args = "one"
    json_capable = True

    def configure(self, parser):
        parser.add_argument("target", metavar="REPO", nargs="?", help="alias (default: current repository)")
        parser.add_argument("--tag", help="this tag instead of the latest")
        parser.add_argument("--branch", help="go back to a branch (and pull it)")
        parser.add_argument("--pre", action="store_true", help="consider pre-releases (-rc, -beta...)")

    def complete(self, ctx, words, current):
        return list(ctx.repos.get_repositories()) if not words else None

    def run(self, ctx, args):
        alias, repo = ctx.repository(args.target or ".")
        path = repo["path"]
        if repo.get("kind") == "virtual":
            raise OmgException(f"{alias} is virtual: `omg materialize {alias}` first, or `omg fetch` to refresh it")
        status = ctx.git.get_status(path)
        if status.staged or status.modified or status.deleted or status.conflicts:
            raise OmgException(f"{alias} has local changes: commit or stash them first")
        before = ctx.git.run(["describe", "--tags", "--always"], path)[1].strip()
        code, _, err = ctx.git.run(["fetch", "--tags", "--quiet", "origin"], path, timeout=120)
        if code != 0:
            raise OmgException(f"fetch failed: {err.strip()}")
        if args.branch:
            target = args.branch
            if ctx.git.run(["checkout", "--quiet", target], path)[0] != 0:
                raise OmgException(f"no branch {target} in {alias}")
            ctx.git.run(["merge", "--ff-only", "--quiet", f"origin/{target}"], path)
        else:
            tags = ctx.git.run(["tag", "--list"], path)[1].split()
            if not args.pre:
                tags = [t for t in tags if not re.search(r"(?i)(rc|alpha|beta|pre|dev)\d*$", t)]
            if args.tag:
                if args.tag not in tags and ctx.git.run(["rev-parse", "--verify", "--quiet", f"refs/tags/{args.tag}"], path)[0]:
                    raise OmgException(f"no tag {args.tag} in {alias}")
                target = args.tag
            elif not tags:
                raise OmgException(f"{alias} has no release tag")
            else:
                target = max(tags, key=version_key)
            code, _, err = ctx.git.run(["-c", "advice.detachedHead=false", "checkout", "--quiet", f"refs/tags/{target}"], path)
            if code != 0:
                raise OmgException(f"checkout of {target} failed: {err.strip()}")
        after = ctx.git.run(["describe", "--tags", "--always"], path)[1].strip()
        return {"alias": alias, "before": before, "after": after, "target": target, "changed": before != after}

    def render(self, ctx, result):
        if result["changed"]:
            LOG(f"{style(result['alias'], fg='blue', bold=True)} {muted(result['before'])} → "
                f"{style(result['after'], fg='peach', bold=True)}", level="success")
        else:
            LOG(f"{result['alias']} is already on {result['after']}", level="info")


COMMAND = UpdateCommand()
