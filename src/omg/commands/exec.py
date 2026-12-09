import sys
import time

from omg.core.command import Command
from omg.core.selector import Selector
from omg.core.tui.colors import muted, style
from omg.core.tui.components import LOG_WARNING, rule, terminal_width
from omg.core.tui.icons import icon
from omg.core.tui.report import OUTCOME_STYLES, LiveReport, summary


class ExecCommand(Command):
    name = "exec"
    icon = "exec"
    group = "git"
    order = 30
    help = "Run a command in many repositories"
    description = ("omg exec runs a command in each selected repository, in parallel, and prints the\n"
                   "output grouped by repository. Everything after `--` is the command.\n"
                   "The variables OMG_REPO and OMG_PATH are set for the command.")
    examples = ["omg exec @all -- git gc", "omg exec tag:node -- npm outdated", "omg exec -s api web -- 'ls | wc -l'"]
    repo_args = "many"
    json_capable = True

    def configure(self, parser):
        parser.add_argument("targets", nargs="*", metavar="REPO", help="aliases or filters (default: every repository)")
        parser.add_argument("-s", "--shell", action="store_true", help="run the command through the shell")
        parser.add_argument("-j", "--jobs", type=int, default=8, help="parallel jobs (default: 8)")
        parser.add_argument("-q", "--quiet", action="store_true", help="only print the summary line per repository")
        parser.add_argument("--timeout", type=float, help="seconds before a command is stopped")

    def parse(self, argv):
        if "--" not in argv:
            self.build_parser().error("missing `-- <command>`")
        split = argv.index("--")
        args = self.build_parser().parse_args(argv[:split])
        args.command = argv[split + 1:]
        if not args.command:
            self.build_parser().error("the command after `--` is empty")
        return args

    def run(self, ctx, args):
        aliases = sorted(ctx.select(Selector.parse(args.targets)), key=str.lower)
        started = time.perf_counter()
        outcomes = ctx.sync.exec_many(aliases, args.command, shell=args.shell, jobs=args.jobs, timeout=args.timeout)
        self.elapsed = time.perf_counter() - started
        self.quiet = args.quiet
        return outcomes

    def render(self, ctx, outcomes):
        if not outcomes:
            LOG_WARNING("There are no repositories matching the selection.")
            return
        live = LiveReport([o.alias for o in outcomes])
        width = min(terminal_width(), 100)
        for outcome in outcomes:
            if self.quiet or not outcome.output.strip():
                live(outcome)
                continue
            glyph, color, _ = OUTCOME_STYLES[outcome.state]
            head = f"{style(icon(glyph), fg=color)} {style(outcome.alias, fg='blue', bold=True)} "
            print()
            print(head + rule(max(4, width - len(outcome.alias) - 4)))
            print(outcome.output.rstrip())
            if outcome.state == "failed":
                print(style(f"  {outcome.message}", fg="red"))
        print()
        print(summary(outcomes, self.elapsed))
        if any(o.state == "failed" for o in outcomes):
            raise SystemExit(1)


COMMAND = ExecCommand()
