import time

from omg.core.command import Command
from omg.core.selector import Selector, add_selector_arguments, selector_from_args
from omg.core.tui.colors import muted, style
from omg.core.tui.components import LOG
from omg.core.tui.icons import icon
from omg.commands.list import ListCommand


class StatusCommand(Command):
    name = "status"
    icon = "status"
    group = "repositories"
    order = 15
    help = "What needs attention, across repositories"
    description = ("omg status fetches the selected repositories (unless --no-fetch) and shows only the\n"
                   "ones that need attention: uncommitted changes, commits to push or to pull, conflicts.")
    examples = ["omg status", "omg status -n tag:work"]
    repo_args = "many"
    json_capable = True

    def configure(self, parser):
        add_selector_arguments(parser)
        parser.add_argument("-n", "--no-fetch", action="store_true", help="do not fetch first (offline)")
        parser.add_argument("-j", "--jobs", type=int, default=8, help="parallel fetch jobs (default: 8)")

    def run(self, ctx, args):
        started = time.perf_counter()
        aliases = ctx.select(args)
        if not args.no_fetch and aliases:
            ctx.sync.fetch(aliases, jobs=args.jobs)
        statuses = ctx.status.statuses(aliases)
        attention = [a for a in aliases if statuses[a].state not in ("clean", "missing", "virtual")]
        self.elapsed = time.perf_counter() - started
        return {"repositories": {a: ctx.repos.get_repository(a) for a in attention},
                "statuses": {a: statuses[a] for a in attention}, "checked": len(aliases)}

    def execute(self, ctx, argv):
        result = self.run(ctx, self.parse(argv))
        if ctx.json:
            from omg.core.command import dumps
            print(dumps([{"alias": a, "status": s} for a, s in result["statuses"].items()]))
        else:
            self.render(ctx, result)
        return result

    def render(self, ctx, result):
        names = ListCommand.sort(list(result["statuses"]), result["statuses"], "status")
        if not names:
            LOG(f"{icon('ok')} {result['checked']} repositories checked: everything is clean and in sync.",
                level="success")
            return
        print()
        print(ListCommand.render_table(names, result["repositories"], result["statuses"]))
        print()
        print(ListCommand.summary(names, result["statuses"], self.elapsed) +
              muted(f"  ·  {result['checked']} checked"))


COMMAND = StatusCommand()
