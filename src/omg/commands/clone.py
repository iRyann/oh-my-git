import os
import sys

from omg.core.command import Command
from omg.core.exceptions import OmgException
from omg.core.tui.components import (ADDING_REPO_TO_REGISTER_MESSAGE, LOG, LOG_SUCCESS, LOG_WARNING,
                                     NEW_REPOSITORY_NAME_QUESTION_ALIAS, PROCEED_QUESTION_MESSAGE,
                                     REPOSITORY_NAME_ALREADY_EXISTS_MESSAGE, alias as alias_style, ask)
from omg.commands.find import register


def repository_name_from_url(url: str) -> str:
    """'git@github.com:me/my.github.io.git' -> 'my.github.io'."""
    name = url.rstrip("/").replace(":", "/").split("/")[-1]
    return name.removesuffix(".git") or "repository"


def default_destination(ctx, remote, profile) -> str:
    """Where to clone: explicit root (profile, then config), laid out flat or by host/owner."""
    root = (profile.root if profile and profile.root else "") or ctx.config.get_config("clone-root")
    if not root:
        return remote.name
    root = os.path.expanduser(root)
    if ctx.config.get_config("clone-layout") == "host" and remote.host and remote.owner:
        return os.path.join(root, remote.host, remote.owner, remote.name)
    return os.path.join(root, remote.name)


class CloneCommand(Command):
    name = "clone"
    icon = "clone"
    group = "repositories"
    order = 25
    help = "Clone & register a repository"
    description = ("omg clone clones a repository and registers it. Shortcuts are accepted\n"
                   "(gh:owner/repo, gl:group/repo, or owner/repo for GitHub). The identity profile is\n"
                   "chosen by your profile rules (or --profile): its SSH key is used for the clone and\n"
                   "its identity is applied to the new repository.\n"
                   "With --virtual nothing is checked out: browse it with ls / cat / shell.")
    examples = ["omg clone gh:iRyann/oh-my-git", "omg clone git@github.com:acme/api.git -t work",
                "omg clone gh:torvalds/linux --virtual"]
    json_capable = True

    def configure(self, parser):
        parser.add_argument("remote_url", help="url or shortcut (gh:owner/repo, gl:group/repo, owner/repo)")
        parser.add_argument("-p", "--path", help="where the repository will be cloned")
        parser.add_argument("-a", "--alias", help="name of the repository in omg")
        parser.add_argument("-t", "--tags", nargs="*", help="tags of the repository")
        parser.add_argument("--profile", help="identity profile to use (default: from your profile rules)")
        parser.add_argument("--virtual", action="store_true", help="do not check anything out: a lazy, virtual repository")
        parser.add_argument("--depth", type=int, help="shallow clone with this history depth")

    def run(self, ctx, args):
        remote = ctx.forges.expand(args.remote_url)
        profile = ctx.profiles.for_url(remote.url, explicit=args.profile or ctx.profile)
        alias = args.alias or remote.name

        while alias in ctx.repos.get_repositories():
            LOG_WARNING(REPOSITORY_NAME_ALREADY_EXISTS_MESSAGE(alias))
            try:
                if not ask(PROCEED_QUESTION_MESSAGE):
                    sys.exit(0)
                alias = input(NEW_REPOSITORY_NAME_QUESTION_ALIAS).strip() or alias
            except (EOFError, KeyboardInterrupt):
                print()
                sys.exit(1)

        if args.virtual:
            data = ctx.vfs.create(alias, remote.url, profile=profile, tags=args.tags)
            LOG_SUCCESS(f"{alias_style(alias)} is a virtual repository. Try 'omg ls {alias}' or 'omg shell {alias}'")
            return {"alias": alias, **data}

        destination = args.path or default_destination(ctx, remote, profile)
        if (os.path.isdir(destination) and os.listdir(destination)) or os.path.isfile(destination):
            raise OmgException(f"{destination} already exists and is not empty")
        parent = os.path.dirname(os.path.abspath(destination))
        os.makedirs(parent, exist_ok=True)
        clone_args = (profile.git_options() if profile else []) + ["clone"]
        if args.depth:
            clone_args += ["--depth", str(args.depth)]
        if ctx.git.call(clone_args + ["--", remote.url, destination]) != 0:
            raise OmgException(f"git clone failed for {remote.url}")

        LOG(ADDING_REPO_TO_REGISTER_MESSAGE(remote.url, alias, args.tags))
        data = register(ctx, alias, os.path.realpath(destination), tags=args.tags, origin=remote.url,
                        profile=profile.name if profile else None)
        ctx.repos.save_repositories()
        ctx.emit("post_clone", alias=alias, path=data["path"], origin=remote.url)
        LOG_SUCCESS(f"{alias_style(alias)} is ready. Try 'omg info {alias}'")
        return {"alias": alias, **data}


COMMAND = CloneCommand()
