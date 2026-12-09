import os
import shutil

from omg.core.command import Command
from omg.core.selector import add_selector_arguments
from omg.core.tui.colors import muted, style
from omg.core.tui.components import LOG, ask, plural, section, terminal_width
from omg.core.tui.icons import icon

LEVELS = {"ok": ("ok", "green"), "warning": ("warning", "yellow"), "error": ("error", "red"), "info": ("info", "blue")}
MIN_GIT = (2, 38)


def git_version(ctx) -> tuple:
    out = ctx.git.run(["--version"])[1]
    numbers = [int(n) for n in __import__("re").findall(r"\d+", out)[:2]]
    return tuple(numbers) if len(numbers) == 2 else (0, 0)


def merged_branches(ctx, path: str):
    status = ctx.git.get_status(path)
    base = None
    for candidate in ("main", "master", "develop", "trunk"):
        if ctx.git.run(["rev-parse", "--verify", "--quiet", candidate], path)[0] == 0:
            base = candidate
            break
    if not base:
        return base, []
    out = ctx.git.run(["branch", "--format=%(refname:short)", "--merged", base], path)[1]
    return base, [b for b in out.split() if b not in (base, status.branch)]


class DoctorCommand(Command):
    name = "doctor"
    icon = "doctor"
    group = "workspace"
    order = 60
    help = "Check the setup and every repository"
    description = ("omg doctor checks your environment (git version, shell integration, fzf, profiles)\n"
                   "and your repositories: vanished paths, broken repositories, missing remotes,\n"
                   "merged branches to clean, and identity problems (wrong email, profile not applied,\n"
                   "commits made with another profile's email, ssh key of the wrong account).")
    examples = ["omg doctor", "omg doctor tag:work --ssh", "omg doctor --fix"]
    repo_args = "many"
    json_capable = True

    def configure(self, parser):
        add_selector_arguments(parser)
        parser.add_argument("--ssh", action="store_true", help="also check that ssh keys authenticate the right account")
        parser.add_argument("--fix", action="store_true", help="apply missing profiles and offer to delete merged branches")

    def run(self, ctx, args):
        report = {"environment": [], "repositories": {}}
        env = report["environment"]
        version = git_version(ctx)
        env.append(("ok" if version >= MIN_GIT else "warning",
                    f"git {'.'.join(map(str, version))}" + ("" if version >= MIN_GIT else
                                                           f" (sparse/virtual features want >= {MIN_GIT[0]}.{MIN_GIT[1]})")))
        env.append(("ok", f"shell integration active ({os.environ['OMG_SHELL']})") if os.environ.get("OMG_SHELL")
                   else ("info", "shell integration not loaded: eval \"$(omg init <shell>)\" for a real `omg cd`"))
        env.append(("ok", "fzf found: fuzzy pickers") if shutil.which("fzf") else ("info", "fzf not found: built-in picker"))
        profiles = ctx.profiles.profiles()
        env.append(("ok", f"{plural(len(profiles), 'profile')}" + (f", default: {ctx.profiles.default}" if ctx.profiles.default else ""))
                   if profiles else ("info", "no identity profile (omg profile add)"))

        for alias in sorted(ctx.select(args), key=str.lower):
            repository = ctx.repos.get_repository(alias)
            path = repository["path"]
            findings = []
            if not os.path.exists(path):
                findings.append(("error", "path vanished (omg rm --missing to forget it)"))
                report["repositories"][alias] = findings
                continue
            status = ctx.status.status_of(repository)
            if status.error:
                findings.append(("error", status.error))
            if repository.get("kind") != "virtual" and not status.error:
                if not ctx.git.run(["remote"], path)[1].strip():
                    findings.append(("warning", "no remote: this work exists only here"))
                base, merged = merged_branches(ctx, path)
                if merged:
                    findings.append(("info", f"{plural(len(merged), 'branch', 'branches')} merged into {base}: {', '.join(merged)}"))
                    if args.fix and ask(f"{alias}: delete {', '.join(merged)}?"):
                        for branch in merged:
                            ctx.git.run(["branch", "-d", branch], path)
                        findings[-1] = ("ok", f"deleted merged branches: {', '.join(merged)}")
            identity = ctx.profiles.diagnose(alias, check_ssh=args.ssh)
            if args.fix and any(level == "error" and "not applied" in message for level, message in identity):
                ctx.profiles.apply(alias)
                ctx.repos.save_repositories()
                identity = ctx.profiles.diagnose(alias, check_ssh=args.ssh)
            findings += [f for f in identity if f[0] != "ok"]
            report["repositories"][alias] = findings
        return report

    def render(self, ctx, report):
        width = min(terminal_width(), 100)
        line = lambda level, message: f"   {style(icon(LEVELS[level][0]), fg=LEVELS[level][1])} {message}"
        print()
        print(" " + section("Environment", glyph="doctor", width=width - 1))
        for level, message in report["environment"]:
            print(line(level, message))
        print()
        print(" " + section("Repositories", glyph="repo", width=width - 1))
        problems = 0
        for alias, findings in report["repositories"].items():
            if not findings:
                continue
            problems += sum(1 for level, _ in findings if level in ("warning", "error"))
            print(f"   {style(alias, fg='blue', bold=True)}")
            for level, message in findings:
                print("  " + line(level, message))
        healthy = sum(1 for f in report["repositories"].values() if not f)
        print(f"   {style(icon('ok'), fg='green')} {plural(healthy, 'repository', 'repositories')} without remark")
        print()
        if problems:
            fixable = any("not applied" in m for f in report["repositories"].values() for _, m in f)
            LOG(f"{plural(problems, 'problem')} found" + (" · `omg doctor --fix` applies missing profiles" if fixable else ""),
                level="warning")
            raise SystemExit(1)
        LOG("All good.", level="success")


COMMAND = DoctorCommand()
