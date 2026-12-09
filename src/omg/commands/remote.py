import os

from omg.core.command import Command
from omg.core.tui.colors import muted, style
from omg.core.tui.components import LOG, plural, relative_time, table, truncate
from omg.core.tui.icons import icon
from omg.services.profiles import normalize_remote


class RemoteCommand(Command):
    name = "remote"
    icon = "cloud"
    group = "repositories"
    order = 27
    help = "Browse the repositories of a forge owner"
    description = ("omg remote ls lists the repositories of a GitHub user/org or a GitLab group, and\n"
                   "marks those you already have. Clone them with `omg clone`, or `--virtual`.")
    examples = ["omg remote ls gh:iRyann", "omg remote ls gl:gitlab-org --all",
                "omg remote ls gitlab.example.com/team"]
    json_capable = True

    def configure(self, parser):
        sub = parser.add_subparsers(dest="action", metavar="ACTION")
        p = sub.add_parser("ls", help="list repositories of an owner")
        p.add_argument("owner", help="gh:owner, gl:group, host/group or owner (GitHub)")
        p.add_argument("-a", "--all", action="store_true", help="include archived repositories and forks")
        p.add_argument("--missing", action="store_true", help="only repositories you do not have")

    def run(self, ctx, args):
        if args.action != "ls":
            self.build_parser().print_help()
            raise SystemExit(2)
        forge, owner, repos = ctx.forges.list_remote(args.owner)
        known = {normalize_remote(r.get("origin", "")): alias for alias, r in ctx.repos.get_repositories().items()}
        result = []
        for repo in repos:
            if not args.all and (repo["archived"] or repo["fork"]):
                continue
            key = f"{forge.host}/{repo['path']}"
            repo = dict(repo, alias=known.get(key))
            if args.missing and repo["alias"]:
                continue
            result.append(repo)
        return {"forge": forge.name, "host": forge.host, "owner": owner, "repositories": result}

    def render(self, ctx, result):
        repos = result["repositories"]
        if not repos:
            LOG(f"No repository for {result['owner']} on {result['forge']}", level="info")
            return
        rows = []
        for repo in repos:
            have = style(icon("ok"), fg="green") if repo["alias"] else muted(icon("dot_empty"))
            name = style(repo["name"], fg="blue", bold=bool(repo["alias"]))
            flags = " ".join(f for f, on in (("archived", repo["archived"]), ("fork", repo["fork"])) if on)
            rows.append([have, name, muted(repo["alias"] or ""), truncate(repo["description"], 50),
                         style(f"★ {repo['stars']}", fg="yellow") if repo["stars"] else "", muted(flags)])
        print()
        print(table(["", "repository", "alias", "description", "", ""], rows))
        have = sum(1 for r in repos if r["alias"])
        count = plural(len(repos), "repository", "repositories")
        prefix = {"github.com": "gh", "gitlab.com": "gl"}.get(result["host"], result["host"])
        print(f"\n {muted(count + f', {have} already cloned')}  {muted('· omg clone')} {prefix}:{result['owner']}/<name>\n")


COMMAND = RemoteCommand()
