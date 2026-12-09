import datetime
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from omg.core.command import Command
from omg.core.selector import add_selector_arguments
from omg.core.tui.colors import muted, style
from omg.core.tui.components import plural, section, terminal_width, truncate
from omg.core.tui.icons import icon

def shades() -> list:
    """surface0 -> green in 5 steps, in the colors of the current flavour."""
    from omg.core.tui import theme
    low, high = theme.hex_to_rgb(theme.palette()["surface0"]), theme.hex_to_rgb(theme.palette()["green"])
    mix = lambda t: "".join(f"{round(a + (b - a) * t):02x}" for a, b in zip(low, high))
    return [mix(t) for t in (0, 0.3, 0.55, 0.8, 1)]
DAYS = ["Mon", "", "Wed", "", "Fri", "", ""]


def my_emails(ctx) -> set:
    emails = {p.email for p in ctx.profiles.profiles().values() if p.email}
    email = ctx.git.run(["config", "--global", "user.email"])[1].strip()
    if email:
        emails.add(email)
    return {e.lower() for e in emails}


def commit_days(ctx, path: str, since: datetime.date, emails=None) -> Counter:
    code, out, _ = ctx.git.run(["log", "--all", f"--since={since.isoformat()}", "--format=%ct %ae"], path, timeout=60)
    days = Counter()
    if code != 0:
        return days
    for line in out.splitlines():
        timestamp, _, author = line.partition(" ")
        if emails and author.lower() not in emails:
            continue
        days[datetime.date.fromtimestamp(int(timestamp))] += 1
    return days


def streaks(days: Counter, today: datetime.date) -> tuple:
    current, longest, run = 0, 0, 0
    day = min(days) if days else today
    while day <= today:
        run = run + 1 if days.get(day) else 0
        longest = max(longest, run)
        day += datetime.timedelta(days=1)
    day = today if days.get(today) else today - datetime.timedelta(days=1)
    while days.get(day):
        current += 1
        day -= datetime.timedelta(days=1)
    return current, longest


def heatmap(days: Counter, start: datetime.date, weeks: int) -> list:
    """7 lines of cells (Monday first), plus a month header."""
    top = max(days.values(), default=0)

    def level(count):
        if not count:
            return 0
        return min(4, 1 + int(3 * count / max(top, 1) + 0.5)) if top > 1 else 4

    lines = []
    for weekday in range(7):
        cells = []
        for week in range(weeks):
            day = start + datetime.timedelta(days=week * 7 + weekday)
            if day > datetime.date.today():
                cells.append("  ")
                continue
            cells.append(style("■ ", fg=shades()[level(days.get(day, 0))]))
        lines.append(muted(f"{DAYS[weekday]:<4}") + "".join(cells))
    header = [" "] * (weeks * 2 + 3)
    previous = None
    for week in range(weeks):
        month = (start + datetime.timedelta(days=week * 7)).month
        if month != previous and "".join(header[week * 2 - 1:week * 2 + 3]).strip() == "":
            name = (start + datetime.timedelta(days=week * 7)).strftime("%b")
            header[week * 2:week * 2 + 3] = list(name)
        previous = month
    months = "".join(header).rstrip()
    return [muted("    " + months)] + lines


class StatsCommand(Command):
    name = "stats"
    icon = "chart"
    group = "repositories"
    order = 22
    help = "Activity heatmap across repositories"
    description = ("omg stats draws a heatmap of the commits made in your repositories (every branch),\n"
                   "with streaks and the most active repositories. --mine keeps only your commits\n"
                   "(emails of your profiles and of the global git config).")
    examples = ["omg stats", "omg stats --mine --weeks 26", "omg stats tag:work"]
    repo_args = "many"
    json_capable = True

    def configure(self, parser):
        add_selector_arguments(parser)
        parser.add_argument("-w", "--weeks", type=int, default=0, help="weeks shown (default: fits the terminal, max 52)")
        parser.add_argument("-m", "--mine", action="store_true", help="only your commits")

    def run(self, ctx, args):
        weeks = args.weeks or max(8, min(52, (min(terminal_width(), 120) - 6) // 2))
        today = datetime.date.today()
        start = today - datetime.timedelta(days=today.weekday() + 7 * (weeks - 1))
        emails = my_emails(ctx) if args.mine else None
        aliases = [a for a in ctx.select(args) if os.path.isdir(ctx.repos.get_repository(a)["path"])
                   and ctx.repos.get_repository(a).get("kind") != "virtual"]
        with ThreadPoolExecutor(max_workers=8) as pool:
            per_repo = dict(zip(aliases, pool.map(
                lambda a: commit_days(ctx, ctx.repos.get_repository(a)["path"], start, emails), aliases)))
        total = Counter()
        for days in per_repo.values():
            total.update(days)
        current, longest = streaks(total, today)
        ranking = sorted(((a, sum(d.values())) for a, d in per_repo.items()), key=lambda x: -x[1])
        weekdays = Counter()
        for day, count in total.items():
            weekdays[day.strftime("%A")] += count
        return {"start": start.isoformat(), "weeks": weeks, "mine": bool(emails),
                "days": {d.isoformat(): c for d, c in sorted(total.items())},
                "commits": sum(total.values()), "active_days": len(total),
                "current_streak": current, "longest_streak": longest,
                "busiest_weekday": weekdays.most_common(1)[0][0] if weekdays else None,
                "repositories": [{"alias": a, "commits": c} for a, c in ranking if c]}

    def render(self, ctx, result):
        width = min(terminal_width(), 120)
        start = datetime.date.fromisoformat(result["start"])
        days = Counter({datetime.date.fromisoformat(d): c for d, c in result["days"].items()})
        title = f"Activity · {result['weeks']} weeks" + (" · your commits" if result["mine"] else "")
        print()
        print(" " + section(title, glyph="fire", width=width - 1))
        print()
        for line in heatmap(days, start, result["weeks"]):
            print("  " + line)
        legend = " ".join(style("■", fg=shade) for shade in shades())
        print("  " + muted("    less ") + legend + muted(" more"))
        print()
        facts = [
            (style(str(result["commits"]), fg="green", bold=True), "commits"),
            (style(str(result["active_days"]), fg="teal", bold=True), "active days"),
            (style(str(result["current_streak"]), fg="peach", bold=True), "day streak"),
            (style(str(result["longest_streak"]), fg="yellow", bold=True), "longest streak"),
        ]
        line = "   ".join(f"{value} {muted(label)}" for value, label in facts)
        if result["busiest_weekday"]:
            line += f"   {muted('busiest:')} {style(result['busiest_weekday'], fg='mauve')}"
        print("  " + line)
        if result["repositories"]:
            print()
            top = result["repositories"][:8]
            peak = top[0]["commits"]
            name_width = max(len(r["alias"]) for r in top)
            for repo in top:
                size = max(1, round(30 * repo["commits"] / peak))
                print(f"  {style(truncate(repo['alias'], 24).ljust(min(name_width, 24)), fg='blue')}  "
                      f"{style('━' * size, fg='mauve')} {muted(str(repo['commits']))}")
        print()


COMMAND = StatsCommand()
