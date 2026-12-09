import os

import omg.core.git as git
from omg.core.command import Command
from omg.core.tui.colors import muted, style
from omg.core.tui.components import (chips, gauge, key_values, pad, panel, plural, relative_time, section,
                                     terminal_width, truncate, visible_len)
from omg.core.tui.icons import icon, origin_icon
from omg.core.tui.status import STATE_COLORS, STATE_LABELS, branch_label, changes_label, sync_label
from omg.core.tui.theme import accent_for
from omg.commands.list import profile_label, short_path


class InfoCommand(Command):
    name = "info"
    icon = "info_cmd"
    group = "repositories"
    order = 20
    help = "Repository dashboard"
    description = ("omg info displays a dashboard about a repository: location, origin, profile, branch,\n"
                   "pending changes, latest release, languages, contributors, recent commits, and\n"
                   "(with a forge token) open pull requests, issues and the latest published release.")
    examples = ["omg info", "omg info api -c 10", "omg --json info api"]
    repo_args = "one"
    json_capable = True

    def configure(self, parser):
        parser.add_argument("repository_proxy", nargs="?", default=".", metavar="REPO",
                            help="alias or path of the repository (default: current directory)")
        parser.add_argument("-c", "--commits", type=int, default=5, help="number of recent commits (default: 5)")
        parser.add_argument("--offline", action="store_true", help="do not query the forge (GitHub, GitLab...)")

    def run(self, ctx, args):
        alias, repository = ctx.repository(args.repository_proxy)
        path = repository["path"]
        status = ctx.status.status_of(repository)
        info = {"alias": alias, "repository": repository, "status": status, "profile": None}
        try:
            profile = ctx.profiles.resolve(alias, repository)
            info["profile"] = profile.name if profile else None
        except Exception:
            pass
        if not status.healthy:
            return info
        info.update({
            "readme": git.get_readme_summary(path) if not status.virtual else ("", ""),
            "release": git.get_latest_tag(path),
            "commit_count": git.count_commits(path),
            "contributors": git.get_contributors(path),
            "languages": git.get_languages(path, virtual=status.virtual),
            "commits": git.get_commits(path, max(0, args.commits)),
        })
        if not args.offline and repository.get("origin"):
            info["forge"] = ctx.forges.repository_summary(repository["origin"], alias=alias)
        return info

    def render(self, ctx, info):
        alias, repository, status = info["alias"], info["repository"], info["status"]
        width = min(terminal_width(), 100)
        origin = repository.get("origin") or ""
        readme, summary = info.get("readme", ("", ""))
        icons = " ".join(repository.get("icons") or [])

        overview = []
        if summary:
            overview += [style(truncate(summary, width - 6), fg="subtext1", italic=True), ""]
        pairs = [
            ("cloud" if status.virtual else "folder", "path",
             style(short_path(repository["path"]), fg="text") + (muted("  (virtual, nothing checked out)") if status.virtual else "")),
            ("globe", "origin", f"{style(origin_icon(origin), fg='lavender')} "
                                f"{style(origin, fg='sapphire', underline=True) if origin else muted('—')}"),
            ("user", "author", style(repository.get("author") or "—", fg="text")),
        ]
        if info.get("profile"):
            pairs.append(("id", "profile", profile_label({"profile": info["profile"]})))
        pairs.append(("tags", "tags", chips(repository.get("tags")) or muted("—")))
        overview += key_values(pairs)
        print()
        print(panel(overview, title=f"{icon('repo')} {alias}{' ' + icons if icons else ''}", title_color="blue",
                    color=STATE_COLORS[status.state], width=width, footer=f"{icon('dot')} {STATE_LABELS[status.state]}"))

        if not status.healthy:
            print()
            print(" " + changes_label(status))
            return

        tag, tag_time = info["release"]
        contributors = info["contributors"]
        upstream = f"{style(status.upstream, fg='subtext1')}  {sync_label(status)}" if status.upstream else sync_label(status)
        print()
        print(" " + section("Git", glyph="branch", width=width - 1))
        lines = [("branch", "branch", branch_label(status))]
        if not status.virtual:
            lines += [("arrow", "upstream", upstream or muted("—")), ("code", "changes", changes_label(status))]
        lines += [
            ("tag", "release", f"{style(tag, fg='peach', bold=True)} {muted('· ' + relative_time(tag_time))}"
                               if tag else muted("no release yet")),
            ("history", "commits", style(str(info["commit_count"]), fg="text")),
            ("users", "contributors", style(str(len(contributors)), fg="text") + (
                muted("  · top: ") + ", ".join(style(n, fg="flamingo") + muted(f" ({c})") for n, c in contributors[:3])
                if contributors else "")),
        ]
        for line in key_values(lines):
            print("   " + line)

        forge = info.get("forge")
        if forge:
            print()
            print(" " + section(forge.get("forge", "Forge"), glyph=forge.get("icon", "globe"), width=width - 1))
            remote_pairs = []
            if forge.get("description"):
                remote_pairs.append(("book", "about", style(truncate(forge["description"], width - 20), fg="subtext1")))
            remote_pairs += [
                ("upload", "pull requests", style(str(forge.get("open_pull_requests", "?")), fg="peach")),
                ("warning", "issues", style(str(forge.get("open_issues", "?")), fg="yellow")),
                ("heart", "stars", style(str(forge.get("stars", "?")), fg="pink")),
            ]
            if forge.get("latest_release"):
                newer = forge["latest_release"] != tag
                remote_pairs.append(("box", "published", style(forge["latest_release"], fg="peach", bold=True) +
                                     (style("  new! run 'omg update " + alias + "'", fg="green") if newer and not status.virtual else "")))
            for line in key_values(remote_pairs):
                print("   " + line)

        languages = info["languages"]
        if languages:
            print()
            print(" " + section("Languages", glyph="code", width=width - 1))
            colors = ["overlay1" if lang == "Other" else accent_for(lang) for lang, _ in languages]
            print("   " + gauge(list(zip([r for _, r in languages], colors)), width=min(60, width - 6)))
            print("   " + "   ".join(style(icon("dot"), fg=c) + " " + style(lang, fg="text") + muted(f" {ratio * 100:.1f}%")
                                     for (lang, ratio), c in zip(languages, colors)))

        commits = info["commits"]
        if commits:
            print()
            print(" " + section("Recent commits", glyph="commit", width=width - 1))
            when_width = max(visible_len(relative_time(c.timestamp)) for c in commits)
            author_width = min(18, max(visible_len(c.author) for c in commits))
            room = max(10, width - 7 - 7 - when_width - author_width - 6)
            for commit in commits:
                print("   " + "  ".join([
                    style(commit.hash, fg="peach"),
                    style(pad(truncate(commit.subject, room), room), fg="text"),
                    style(pad(truncate(commit.author, author_width), author_width), fg="flamingo"),
                    muted(pad(relative_time(commit.timestamp), when_width, "right")),
                ]))
        if readme:
            print()
            print(" " + muted(f"{icon('book')} {readme}  ·  {plural(status.stashes, 'stash', 'stashes')}"))
        print()


COMMAND = InfoCommand()
