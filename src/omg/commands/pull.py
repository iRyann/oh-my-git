import time

from omg.core.command import Command
from omg.core.selector import add_selector_arguments, selector_from_args
from omg.core.tui.components import LOG_WARNING
from omg.core.tui.report import LiveReport, summary


class PullCommand(Command):
    name = "pull"
    icon = "pull"
    group = "git"
    order = 10
    help = "Pull repositories (in parallel)"
    description = ("omg pull integrates the changes of the upstream branch of each selected repository,\n"
                   "in parallel, fast-forward only by default. Repositories without upstream are skipped.\n"
                   "Virtual repositories are refreshed. Without selection, every repository is pulled.")
    examples = ["omg pull", "omg pull api web", "omg pull tag:work state:behind", "omg pull -r -j 4 @all"]
    repo_args = "many"
    json_capable = True

    def configure(self, parser):
        add_selector_arguments(parser)
        parser.add_argument("-r", "--rebase", action="store_true", help="rebase local commits instead of fast-forward only")
        parser.add_argument("-j", "--jobs", type=int, default=8, help="parallel jobs (default: 8)")

    def run(self, ctx, args):
        aliases = ctx.select(args)
        if not aliases:
            return []
        started = time.perf_counter()
        live = None if ctx.json else LiveReport(aliases)
        if live:
            print()
        outcomes = ctx.sync.pull(sorted(aliases, key=str.lower), rebase=args.rebase, jobs=args.jobs, on_done=live)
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


COMMAND = PullCommand()
