import os
import time

from omg.core.command import Command, dumps

MANIFEST_VERSION = 1


def manifest(ctx, aliases) -> dict:
    home = os.path.expanduser("~")
    repositories = []
    for alias in sorted(aliases, key=str.lower):
        repo = ctx.repos.get_repository(alias)
        if not repo.get("origin"):
            continue
        path = repo["path"]
        if path.startswith(home + os.sep):
            path = "~" + path[len(home):]
        repositories.append({k: v for k, v in {
            "alias": alias, "origin": repo["origin"], "path": path, "tags": repo.get("tags") or [],
            "icons": repo.get("icons") or [], "profile": repo.get("profile"), "kind": repo.get("kind", "local"),
        }.items() if v not in (None, [], "")})
    used = {r.get("profile") for r in repositories}
    profiles = {name: {k: v for k, v in p.to_json().items() if k != "name" and v}
                for name, p in ctx.profiles.profiles().items() if name in used}
    return {"omg_manifest": MANIFEST_VERSION, "exported_at": int(time.time()),
            "profiles": profiles, "repositories": repositories}


class ExportCommand(Command):
    name = "export"
    icon = "upload"
    group = "repositories"
    order = 80
    help = "Export your repositories as a manifest"
    description = ("omg export writes a JSON manifest of your repositories (origin, path, tags, icons,\n"
                   "profile) and of the profiles they use. Recreate the setup on another machine with\n"
                   "`omg bootstrap manifest.json`. Tokens are never exported (only where they come from).\n"
                   "Repositories without a remote are skipped.")
    examples = ["omg export > ~/dotfiles/omg.json", "omg export tag:work -o work.json"]
    repo_args = "many"

    def configure(self, parser):
        from omg.core.selector import add_selector_arguments
        add_selector_arguments(parser)
        parser.add_argument("-o", "--output", help="file to write (default: stdout)")

    def run(self, ctx, args):
        data = manifest(ctx, ctx.select(args))
        if args.output:
            from omg.core import store
            store.write_json(os.path.abspath(args.output), data)
        return data

    def render(self, ctx, data):
        from omg.core.tui.components import LOG, plural
        if self.args_output:
            LOG(f"{plural(len(data['repositories']), 'repository', 'repositories')} exported", level="success")
        else:
            print(dumps(data))

    def execute(self, ctx, argv):
        args = self.parse(argv)
        self.args_output = args.output
        data = self.run(ctx, args)
        self.render(ctx, data)
        return data


COMMAND = ExportCommand()
