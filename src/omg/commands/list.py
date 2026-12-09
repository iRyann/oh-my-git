import os
import time
from typing import Dict, List

from omg.core.command import Command
from omg.core.selector import Selector
from omg.core.tui.colors import muted, style
from omg.core.tui.components import (LOG, LOG_WARNING, chips, key_values, pad, panel, plural, relative_time, table,
                                     terminal_width, truncate, visible_len)
from omg.core.tui.icons import icon, origin_icon
from omg.core.tui.status import (STATE_COLORS, STATE_LABELS, branch_label, changes_label, state_dot, sync_label)
from omg.core.tui.theme import accent_for

# sort priority: what needs attention first
STATE_PRIORITY = ["conflict", "error", "dirty", "diverged", "ahead", "behind", "clean", "virtual", "missing"]


def short_path(path: str) -> str:
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home) else path


def display_name(name: str, repository: dict) -> str:
    icons = " ".join(repository.get("icons") or [])
    return style(name, fg="blue", bold=True) + (f" {icons}" if icons else "")


def profile_label(repository: dict) -> str:
    profile = repository.get("profile")
    return style(f"{icon('id')} {profile}", fg=accent_for("profile:" + profile)) if profile else ""


class ListCommand(Command):
    name = "list"
    icon = "list"
    group = "repositories"
    order = 10
    aliases = ("ls-repos",)
    help = "List repositories & their status"
    description = ("omg list shows the registered repositories with their branch, pending changes,\n"
                   "sync state, last commit, profile and tags.")
    examples = ["omg list", "omg list -d", "omg list tag:work -s recent", "omg --json list state:dirty"]
    repo_args = "many"
    json_capable = True

    def configure(self, parser):
        display = parser.add_mutually_exclusive_group()
        display.add_argument("-l", "--inline", "--long", dest="long", action="store_true",
                             help="display one detailed card per repository")
        display.add_argument("-g", "--grid", action="store_true", help="display a compact grid of repository names")
        parser.add_argument("targets", nargs="*", metavar="REPO",
                            help="aliases, globs or filters (tag:work state:dirty profile:perso ...)")
        parser.add_argument("-S", "--no-status", action="store_true", help="do not query git (faster)")
        parser.add_argument("-s", "--sort", choices=["name", "recent", "status"], default="name",
                            help="sort the repositories (default: name)")
        parser.add_argument("-d", "--dirty", action="store_true",
                            help="only show repositories that need attention (changes, unpushed, unpulled...)")
        # historical filters, translated to selector tokens
        parser.add_argument("-n", "--names", nargs="*", help="filters the repositories by name")
        parser.add_argument("-p", "--paths", nargs="*", help="filters the repositories by path")
        parser.add_argument("-a", "--authors", nargs="*", help="filters the repositories by author")
        parser.add_argument("-t", "--tags", nargs="*", help="filters the repositories by tags")
        parser.add_argument("-o", "--origins", nargs="*", help="filters the repositories by origin")

    def run(self, ctx, args):
        started = time.perf_counter()
        tokens = list(args.targets)
        for option, key in ((args.names, "name"), (args.paths, "path"), (args.authors, "author"),
                            (args.tags, "tag"), (args.origins, "origin")):
            tokens += [f"{key}:{value}" for value in option or []]
        if args.dirty:
            tokens += ["@attention"]
        selector = Selector.parse(tokens)
        repositories = ctx.repos.get_repositories()
        names = ctx.select(selector)

        with_status = ctx.json or not args.no_status or args.sort in ("recent", "status")
        statuses = ctx.status.statuses(names) if with_status else {}
        names = self.sort(names, statuses, args.sort)
        return {"names": names, "repositories": {n: repositories[n] for n in names}, "statuses": statuses,
                "elapsed": time.perf_counter() - started, "args": args, "empty_register": not repositories}

    @staticmethod
    def sort(names: List[str], statuses: Dict, key: str) -> List[str]:
        if key == "recent":
            def last(name):
                status = statuses.get(name)
                return -(status.last_commit.timestamp if status and status.last_commit else 0)
            return sorted(names, key=lambda n: (last(n), n.lower()))
        if key == "status" and statuses:
            def priority(name):
                status = statuses.get(name)
                return STATE_PRIORITY.index(status.state) if status else len(STATE_PRIORITY)
            return sorted(names, key=lambda n: (priority(n), n.lower()))
        return sorted(names, key=str.lower)

    # ---------------------------------------------------------------- output
    def execute(self, ctx, argv):
        args = self.parse(argv)
        result = self.run(ctx, args)
        if ctx.json:
            from omg.core.command import dumps
            print(dumps([{"alias": n, **result["repositories"][n], "status": result["statuses"].get(n)}
                         for n in result["names"]]))
        else:
            self.render(ctx, result)
        return result

    def render(self, ctx, result):
        names, args = result["names"], result["args"]
        if not names:
            if result["empty_register"]:
                LOG_WARNING("No repository registered yet. Register some with "
                            f"{style('omg clone', fg='peach')} or {style('omg find', fg='peach')}.")
            elif args.dirty:
                LOG(f"{icon('ok')} Everything is clean and in sync.", level="success")
            else:
                LOG_WARNING("No repository matches.")
            return
        repositories, statuses = result["repositories"], result["statuses"]
        if args.long:
            output = self.render_cards(names, repositories, statuses)
        elif args.grid:
            output = self.render_grid(names, repositories, statuses)
        else:
            output = self.render_table(names, repositories, statuses)
        print()
        print(output)
        print()
        print(self.summary(names, statuses, result["elapsed"]))

    @staticmethod
    def render_table(names, repositories, statuses) -> str:
        width = terminal_width()
        show_status = bool(statuses)
        show_profile = any(repositories[n].get("profile") for n in names)
        headers = ["", "repository"]
        if show_status:
            headers += ["branch", "changes", "sync", "last commit"]
        if show_profile:
            headers += ["profile"]
        headers += ["tags"]

        def last_commit(status, room=None):
            if not (status and status.last_commit):
                return muted("—")
            commit = status.last_commit
            subject = commit.subject if room is None else truncate(commit.subject, max(1, room - 9))
            return f"{style(pad(relative_time(commit.timestamp), 8), fg='overlay1')} {style(subject, fg='subtext1')}"

        rows = []
        for name in names:
            repository = repositories[name]
            status = statuses.get(name)
            row = [state_dot(status) if show_status else style(icon("cloud" if repository.get("kind") == "virtual" else "repo"), fg="lavender"),
                   display_name(name, repository)]
            if show_status:
                row += [branch_label(status), changes_label(status), sync_label(status), last_commit(status)]
            if show_profile:
                row.append(profile_label(repository))
            row.append(chips(repository.get("tags")))
            rows.append(row)

        if show_status:  # give the remaining room to the "last commit" column
            index = headers.index("last commit")
            fixed = sum(max(visible_len(h), max((visible_len(r[i]) for r in rows), default=0)) + 2
                        for i, h in enumerate(headers) if i != index) + 1
            room = max(20, width - fixed - 2)
            for name, row in zip(names, rows):
                if visible_len(row[index]) > room:
                    row[index] = last_commit(statuses.get(name), room)
        return table(headers, rows)

    @staticmethod
    def render_cards(names, repositories, statuses) -> str:
        cards = []
        width = min(terminal_width(), 100)
        for name in names:
            repository = repositories[name]
            status = statuses.get(name)
            origin = repository.get("origin")
            pairs = [
                ("folder", "path", style(short_path(repository["path"]), fg="text")),
                ("globe", "origin", f"{style(origin_icon(origin), fg='lavender')} "
                                    f"{style(origin or '—', fg='sapphire', underline=bool(origin))}"),
                ("user", "author", style(repository.get("author") or "—", fg="text")),
            ]
            if repository.get("profile"):
                pairs.append(("id", "profile", profile_label(repository)))
            if status:
                pairs += [
                    ("branch", "branch", f"{branch_label(status)}  {sync_label(status)}"),
                    ("code", "changes", changes_label(status)),
                    ("commit", "last commit",
                     f"{style(status.last_commit.hash, fg='peach')} {style(status.last_commit.subject, fg='text')} "
                     f"{muted('· ' + relative_time(status.last_commit.timestamp))}" if status.last_commit else muted("—")),
                ]
            if repository.get("tags"):
                pairs.append(("tags", "tags", chips(repository["tags"])))
            icons = " ".join(repository.get("icons") or [])
            title = f"{icon('repo')} {name}{' ' + icons if icons else ''}"
            color = STATE_COLORS[status.state] if status else "surface2"
            cards.append(panel(key_values(pairs), title=title, color=color, title_color="blue", width=width,
                               footer=STATE_LABELS[status.state] if status else ""))
        return "\n".join(cards)

    @staticmethod
    def render_grid(names, repositories, statuses) -> str:
        cells = [f"{state_dot(statuses.get(n)) if statuses else style(icon('repo'), fg='lavender')} "
                 f"{display_name(n, repositories[n])}" for n in names]
        cell_width = max(visible_len(c) for c in cells) + 3
        per_line = max(1, terminal_width() // cell_width)
        return "\n".join(" " + "".join(pad(c, cell_width) for c in cells[i:i + per_line]).rstrip()
                         for i in range(0, len(cells), per_line))

    @staticmethod
    def summary(names, statuses, elapsed) -> str:
        parts = [style(f"{icon('bolt')} {plural(len(names), 'repository', 'repositories')}", fg="mauve", bold=True)]
        counts: Dict[str, int] = {}
        for status in (statuses.get(n) for n in names):
            if status:
                counts[status.state] = counts.get(status.state, 0) + 1
        for state in STATE_PRIORITY:
            if counts.get(state):
                parts.append(style(f"{icon('dot')} {counts[state]} {STATE_LABELS[state]}", fg=STATE_COLORS[state]))
        parts.append(muted(f"in {elapsed * 1000:.0f}ms"))
        return " " + muted("  ·  ").join(parts)


COMMAND = ListCommand()
