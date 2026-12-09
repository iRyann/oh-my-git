from omg.core.command import Command
from omg.core.selector import add_selector_arguments
from omg.core.tui.colors import muted, style
from omg.core.tui.components import LOG, pad, plural, visible_len
from omg.core.tui.icons import icon


class UnpushedCommand(Command):
    name = "unpushed"
    icon = "upload"
    group = "git"
    order = 40
    help = "Work that exists only on this machine"
    description = ("omg unpushed lists everything that would be lost if this machine disappeared:\n"
                   "commits not pushed, local branches without upstream, stashes, uncommitted changes,\n"
                   "and repositories without any remote. Run it before wiping or leaving a machine.")
    repo_args = "many"
    json_capable = True

    def configure(self, parser):
        add_selector_arguments(parser)

    def run(self, ctx, args):
        aliases = sorted(ctx.select(args), key=str.lower)
        reports = ctx.sync.parallel(aliases, ctx.sync.unpushed_one)
        return [r for r in reports if not r.empty]

    def render(self, ctx, reports):
        if not reports:
            LOG(f"{icon('ok')} Nothing unpushed: you can leave this machine.", level="success")
            return
        width = max(visible_len(r.alias) for r in reports)
        print()
        for report in reports:
            parts = []
            if report.no_remote:
                parts.append(style("no remote at all", fg="red", bold=True))
            for branch, ahead in report.branches_ahead.items():
                parts.append(style(f"{icon('branch')} {branch} ⇡{ahead}", fg="sapphire"))
            for branch in report.branches_without_upstream:
                parts.append(style(f"{icon('branch')} {branch} (never pushed)", fg="peach"))
            if report.stashes:
                parts.append(style(f"{icon('stash')} {plural(report.stashes, 'stash', 'stashes')}", fg="lavender"))
            if report.uncommitted:
                parts.append(style(f"~{report.uncommitted} uncommitted", fg="yellow"))
            print(f" {style(icon('warning'), fg='yellow')} {pad(style(report.alias, fg='blue', bold=True), width)}  "
                  + muted("  ·  ").join(parts))
        print()
        LOG(f"{plural(len(reports), 'repository', 'repositories')} with work that exists only here.", level="warning")


COMMAND = UnpushedCommand()
