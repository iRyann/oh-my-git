import time

from omg.core.command import Command
from omg.core.selector import add_selector_arguments
from omg.core.tui.components import LOG_WARNING
from omg.core.tui.report import LiveReport, summary


class FetchCommand(Command):
    name = "fetch"
    icon = "fetch"
    group = "git"
    order = 20
    help = "Fetch repositories (in parallel)"
    description = ("omg fetch downloads new commits of every remote, in parallel, without touching\n"
                   "the work trees: afterwards `omg list` / `omg status` show what is to pull.")
    examples = ["omg fetch", "omg fetch tag:work"]
    repo_args = "many"
    json_capable = True

    def configure(self, parser):
        add_selector_arguments(parser)
        parser.add_argument("-j", "--jobs", type=int, default=8, help="parallel jobs (default: 8)")

    def run(self, ctx, args):
        aliases = sorted(ctx.select(args), key=str.lower)
        started = time.perf_counter()
        live = None if ctx.json else LiveReport(aliases)
        if live and aliases:
            print()
        outcomes = ctx.sync.fetch(aliases, jobs=args.jobs, on_done=live)
        self.elapsed = time.perf_counter() - started
        return outcomes

    def render(self, ctx, outcomes):
        if not outcomes:
            LOG_WARNING("There are no repositories matching the selection.")
            return
        print()
        print(summary(outcomes, self.elapsed))
        if any(o.state == "failed" for o in outcomes):
            raise SystemExit(1)


COMMAND = FetchCommand()
