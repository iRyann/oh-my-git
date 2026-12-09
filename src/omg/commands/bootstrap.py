import json
import os

from omg.core.command import Command
from omg.core.exceptions import OmgException
from omg.core.tui.colors import muted, style
from omg.core.tui.components import LOG, ask, plural
from omg.core.tui.icons import icon
from omg.services.profiles import Profile


class BootstrapCommand(Command):
    name = "bootstrap"
    icon = "box"
    group = "repositories"
    order = 85
    help = "Clone everything listed in a manifest"
    description = ("omg bootstrap reads a manifest written by `omg export` (a file or an url), creates\n"
                   "the missing profiles, then clones every repository not already registered, with its\n"
                   "tags, icons and profile. Virtual repositories stay virtual.")
    examples = ["omg bootstrap ~/dotfiles/omg.json", "omg bootstrap omg.json --only tag:work --dry-run"]
    json_capable = True

    def configure(self, parser):
        parser.add_argument("manifest", help="file written by omg export (or - for stdin)")
        parser.add_argument("--only", nargs="*", default=[], metavar="FILTER",
                            help="only these entries: alias, tag:x, profile:x")
        parser.add_argument("--dry-run", action="store_true", help="show what would be done")
        parser.add_argument("-y", "--yes", action="store_true", help="do not ask")

    @staticmethod
    def load(path):
        import sys
        try:
            text = sys.stdin.read() if path == "-" else open(os.path.expanduser(path), encoding="utf-8").read()
            data = json.loads(text)
        except (OSError, json.JSONDecodeError) as error:
            raise OmgException(f"cannot read the manifest {path}: {error}")
        if not isinstance(data, dict) or "repositories" not in data:
            raise OmgException(f"{path} is not an omg manifest (see omg export)")
        return data

    @staticmethod
    def wanted(entry, filters):
        if not filters:
            return True
        for token in filters:
            key, _, value = token.partition(":")
            if not value and entry["alias"] == token:
                return True
            if key == "tag" and value in entry.get("tags", []):
                return True
            if key == "profile" and entry.get("profile") == value:
                return True
        return False

    def run(self, ctx, args):
        from omg.modules import run_command
        data = self.load(args.manifest)
        known_origins = {r.get("origin") for r in ctx.repos.get_repositories().values()}
        plan = {"profiles": [], "clone": [], "skip": []}
        for name, raw in (data.get("profiles") or {}).items():
            if name not in ctx.profiles.profiles():
                plan["profiles"].append(name)
        for entry in data["repositories"]:
            if not self.wanted(entry, args.only):
                continue
            if entry["origin"] in known_origins or entry["alias"] in ctx.repos.get_repositories():
                plan["skip"].append(entry["alias"])
            else:
                plan["clone"].append(entry)
        if args.dry_run:
            return {"dry_run": True, **plan}
        if not args.yes and not ctx.json and plan["clone"] and not ask(
                f"Clone {plural(len(plan['clone']), 'repository', 'repositories')}?", default_yes=True):
            raise SystemExit(0)
        for name in plan["profiles"]:
            raw = data["profiles"][name]
            known = {k: v for k, v in raw.items() if k in Profile.__dataclass_fields__ and k != "name"}
            ctx.profiles.put(Profile(name=name, **known))
        done, failed = [], {}
        for entry in plan["clone"]:
            argv = [entry["origin"], "-a", entry["alias"]]
            if entry.get("kind") == "virtual":
                argv.append("--virtual")
            elif entry.get("path"):
                argv += ["-p", os.path.expanduser(entry["path"])]
            if entry.get("tags"):
                argv += ["-t", *entry["tags"]]
            if entry.get("profile"):
                argv += ["--profile", entry["profile"]]
            try:
                run_command("clone", argv, ctx)
                if entry.get("icons"):
                    ctx.repos.update_repository(entry["alias"], {"icons": entry["icons"]})
                    ctx.repos.save_repositories()
                done.append(entry["alias"])
            except (OmgException, SystemExit) as error:
                failed[entry["alias"]] = str(getattr(error, "message", error))
        return {"profiles": plan["profiles"], "cloned": done, "failed": failed, "skip": plan["skip"]}

    def render(self, ctx, result):
        if result.get("dry_run"):
            for name in result["profiles"]:
                print(f"  {style('+', fg='green')} profile {style(name, fg='mauve')}")
            for entry in result["clone"]:
                print(f"  {style('+', fg='green')} {style(entry['alias'], fg='blue')} {muted(entry['origin'])}")
            for alias in result["skip"]:
                print(f"  {muted('= ' + alias + ' (already there)')}")
            return
        for alias, error in result["failed"].items():
            print(f"  {style(icon('error'), fg='red')} {alias}: {error}")
        LOG(f"{len(result['cloned'])} cloned, {len(result['skip'])} already there, {len(result['failed'])} failed",
            level="error" if result["failed"] else "success")
        if result["failed"]:
            raise SystemExit(1)


COMMAND = BootstrapCommand()
