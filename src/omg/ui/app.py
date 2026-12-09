"""omg ui: a LazyGit-like dashboard of every repository, in Catppuccin colors."""
import os
import subprocess

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import DataTable, Footer, Input, Static

from omg.core import git
from omg.core.context import Context
from omg.core.tui import theme
from omg.core.tui.components import relative_time
from omg.core.tui.icons import icon
from omg.core.tui.status import STATE_COLORS, STATE_LABELS


def color(name: str) -> str:
    return "#" + theme.palette()[name]


def css() -> str:
    p = {name: "#" + value for name, value in theme.palette().items()}
    return f"""
    Screen {{ background: {p['base']}; color: {p['text']}; }}
    #title {{ height: 1; background: {p['mantle']}; color: {p['mauve']}; text-style: bold; padding: 0 1; }}
    #body {{ height: 1fr; }}
    #left {{ width: 3fr; border: round {p['surface1']}; border-title-color: {p['mauve']}; }}
    #left:focus-within {{ border: round {p['mauve']}; }}
    #right {{ width: 2fr; border: round {p['surface1']}; border-title-color: {p['blue']}; padding: 0 1; }}
    DataTable {{ background: {p['base']}; height: 1fr; }}
    DataTable > .datatable--header {{ background: {p['base']}; color: {p['subtext0']}; text-style: bold; }}
    DataTable > .datatable--cursor {{ background: {p['surface0']}; }}
    #filter {{ display: none; border: round {p['yellow']}; background: {p['mantle']}; height: 3; }}
    #filter.visible {{ display: block; }}
    #log {{ height: auto; max-height: 6; color: {p['subtext0']}; padding: 0 1; background: {p['mantle']}; }}
    Footer {{ background: {p['mantle']}; }}
    """


class OmgApp(App):
    TITLE = "oh-my-git"
    BINDINGS = [
        Binding("q", "quit", "quit"),
        Binding("slash", "filter", "filter"),
        Binding("r", "refresh", "refresh"),
        Binding("f", "fetch", "fetch"),
        Binding("p", "pull", "pull"),
        Binding("F", "fetch(True)", "fetch all", show=False),
        Binding("P", "pull(True)", "pull all", show=False),
        Binding("e", "edit", "edit"),
        Binding("o", "browse", "browser"),
        Binding("enter", "cd", "cd"),
        Binding("escape", "clear_filter", "clear", show=False),
    ]

    def __init__(self, ctx: Context = None):
        self.ctx = ctx or Context()
        self.CSS = css()
        super().__init__()
        self.statuses = {}
        self.filter_text = ""
        self.chosen_path = None

    # ------------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        yield Static(f" {icon('app')}  oh-my-git", id="title")
        with Horizontal(id="body"):
            with Vertical(id="left"):
                yield Input(placeholder="filter: text, tag:x, state:dirty…", id="filter")
                yield DataTable(id="repos", cursor_type="row", zebra_stripes=False)
            with VerticalScroll(id="right"):
                yield Static("", id="details")
        yield Static("", id="log")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#left").border_title = f"{icon('repo')} Repositories"
        self.query_one("#right").border_title = f"{icon('info')} Details"
        table = self.query_one(DataTable)
        for label in ("", "repository", "branch", "sync", "changes", "tags"):
            table.add_column(label, key=label or "state")
        table.focus()
        self.load()

    # ------------------------------------------------------------------ data
    def aliases(self):
        aliases = sorted(self.ctx.repos.get_repositories(), key=str.lower)
        text = self.filter_text.strip()
        if not text:
            return aliases
        if ":" in text:
            try:
                return self.ctx.select(text.split(), default_all=False)
            except Exception:
                return []
        return [a for a in aliases if text.lower() in a.lower()]

    @work(thread=True, exclusive=True, group="status")
    def load(self) -> None:
        aliases = sorted(self.ctx.repos.get_repositories(), key=str.lower)
        statuses = self.ctx.status.statuses(aliases)
        self.call_from_thread(self.show, statuses)

    def show(self, statuses) -> None:
        self.statuses = statuses
        table = self.query_one(DataTable)
        current = self.current_alias()
        table.clear()
        for alias in self.aliases():
            status = statuses.get(alias)
            repo = self.ctx.repos.get_repository(alias)
            state = status.state if status else "missing"
            dot = Text(icon("cloud") if state == "virtual" else icon("dot"), style=color(STATE_COLORS[state]))
            name = Text(alias, style=f"bold {color('blue')}")
            branch = Text(status.branch or "—" if status else "—", style=color("mauve"))
            sync = Text()
            if status and status.ahead:
                sync.append(f"↑{status.ahead} ", style=color("sapphire"))
            if status and status.behind:
                sync.append(f"↓{status.behind}", style=color("sky"))
            changes = Text(STATE_LABELS[state], style=color(STATE_COLORS[state]))
            if status and status.changes:
                changes = Text(f"{status.changes} changed", style=color("yellow"))
            tags = Text(" ".join(f"#{t}" for t in repo.get("tags", [])), style=color("overlay1"))
            table.add_row(dot, name, branch, sync, changes, tags, key=alias)
        if current in self.aliases():
            table.move_cursor(row=self.aliases().index(current))
        self.update_details()
        clean = sum(1 for s in statuses.values() if s.state == "clean")
        self.query_one("#title", Static).update(
            Text.assemble((f" {icon('app')}  oh-my-git", f"bold {color('mauve')}"),
                          (f"   {len(statuses)} repositories · {clean} clean · "
                           f"{len(statuses) - clean} need attention", color("subtext0"))))

    def current_alias(self):
        table = self.query_one(DataTable)
        if not table.row_count:
            return None
        try:
            return table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        except Exception:
            return None

    def on_data_table_row_highlighted(self, event) -> None:
        self.update_details()

    def on_data_table_row_selected(self, event) -> None:
        self.action_cd()

    def update_details(self) -> None:
        alias = self.current_alias()
        details = self.query_one("#details", Static)
        if alias is None:
            details.update(Text("No repository", style=color("overlay0")))
            return
        repo = self.ctx.repos.get_repository(alias)
        status = self.statuses.get(alias)
        text = Text()
        text.append(f"{alias}\n", style=f"bold {color('mauve')}")
        text.append(f"{repo['path']}\n", style=color("overlay1"))
        if repo.get("origin"):
            text.append(f"{icon('globe')} {repo['origin']}\n", style=color("sapphire"))
        if repo.get("profile"):
            text.append(f"{icon('id')} profile {repo['profile']}\n", style=color("pink"))
        if status:
            text.append(f"\n{icon('branch')} {status.branch or '—'}", style=color("mauve"))
            if status.upstream:
                text.append(f" → {status.upstream}", style=color("overlay1"))
            text.append(f"\n{STATE_LABELS[status.state]}\n", style=color(STATE_COLORS[status.state]))
            for label, count, name in (("staged", status.staged, "green"), ("modified", status.modified, "yellow"),
                                       ("untracked", status.untracked, "overlay1"), ("stashes", status.stashes, "peach")):
                if count:
                    text.append(f"  {count} {label}\n", style=color(name))
        if os.path.isdir(repo["path"]):
            commits = git.get_commits(repo["path"], 8)
            if commits:
                text.append(f"\n{icon('history')} Recent commits\n", style=f"bold {color('blue')}")
                for commit in commits:
                    text.append(f"{commit.hash[:7]} ", style=color("yellow"))
                    text.append(f"{commit.subject[:60]}")
                    text.append(f"  {relative_time(commit.timestamp)}\n", style=color("overlay0"))
            languages = git.get_languages(repo["path"], virtual=repo.get("kind") == "virtual")
            if languages:
                text.append(f"\n{icon('code')} ", style=color("blue"))
                text.append("  ".join(f"{name} {share * 100:.0f}%" for name, share in languages), style=color("subtext1"))
        details.update(text)

    def status_line(self, message: str, level: str = "text") -> None:
        self.query_one("#log", Static).update(Text(message, style=color(level)))

    # ------------------------------------------------------------------ actions
    def action_refresh(self) -> None:
        self.status_line("refreshing…", "overlay1")
        self.load()

    def action_filter(self) -> None:
        box = self.query_one("#filter", Input)
        box.add_class("visible")
        box.focus()

    def action_clear_filter(self) -> None:
        box = self.query_one("#filter", Input)
        box.value = ""
        box.remove_class("visible")
        self.filter_text = ""
        self.show(self.statuses)
        self.query_one(DataTable).focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        self.filter_text = event.value
        self.show(self.statuses)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.query_one(DataTable).focus()

    def targets(self, everything: bool):
        if everything:
            return self.aliases()
        alias = self.current_alias()
        return [alias] if alias else []

    @work(thread=True, group="sync")
    def action_fetch(self, everything: bool = False) -> None:
        aliases = self.targets(everything)
        self.call_from_thread(self.status_line, f"fetching {len(aliases)}…", "overlay1")
        outcomes = self.ctx.sync.fetch(aliases)
        failed = [o.alias for o in outcomes if o.state == "failed"]
        self.call_from_thread(self.status_line, f"fetch: {len(outcomes) - len(failed)} ok" +
                              (f", failed: {', '.join(failed)}" if failed else ""), "red" if failed else "green")
        self.call_from_thread(self.load)

    @work(thread=True, group="sync")
    def action_pull(self, everything: bool = False) -> None:
        aliases = self.targets(everything)
        self.call_from_thread(self.status_line, f"pulling {len(aliases)}…", "overlay1")
        outcomes = self.ctx.sync.pull(aliases)
        summary = ", ".join(f"{o.alias}: {o.message}" for o in outcomes)
        failed = any(o.state == "failed" for o in outcomes)
        self.call_from_thread(self.status_line, summary or "nothing to pull", "red" if failed else "green")
        self.call_from_thread(self.load)

    def action_edit(self) -> None:
        alias = self.current_alias()
        if alias:
            editor = self.ctx.config.get_config("prefered-editor") or os.environ.get("EDITOR", "vi")
            with self.suspend():
                subprocess.call([*editor.split(), self.ctx.repos.get_repository(alias)["path"]])

    def action_browse(self) -> None:
        alias = self.current_alias()
        url = git.web_url(self.ctx.repos.get_repository(alias).get("origin", "")) if alias else ""
        if url:
            import webbrowser
            webbrowser.open(url)
            self.status_line(f"opened {url}", "green")

    def action_cd(self) -> None:
        alias = self.current_alias()
        if alias:
            self.chosen_path = self.ctx.repos.get_repository(alias)["path"]
            self.exit(self.chosen_path)


def run(ctx: Context = None):
    return OmgApp(ctx).run()
