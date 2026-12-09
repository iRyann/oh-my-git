import argparse
import os

from omg.core.command import Command
from omg.core.selector import Selector, add_selector_arguments, selector_from_args
from omg.core.tui.colors import muted, style
from omg.core.tui.components import LOG, chips, key_values, panel, plural, table, terminal_width
from omg.core.tui.icons import icon
from omg.services.profiles import Profile

SUBCOMMANDS = ("ls", "add", "set", "show", "rm", "default", "apply", "doctor")


def _forge_spec(value: str) -> tuple:
    """host=user[:token_cmd]  or  host=user@env:VAR"""
    host, _, account = value.partition("=")
    if not host or not account:
        raise argparse.ArgumentTypeError("expected host=user, host=user@env:VAR or host=user@cmd:COMMAND")
    user, _, secret = account.partition("@")
    entry = {"user": user}
    if secret.startswith("env:"):
        entry["token_env"] = secret[4:]
    elif secret.startswith("cmd:"):
        entry["token_cmd"] = secret[4:]
    elif secret:
        raise argparse.ArgumentTypeError("the token is given by env:VAR or cmd:COMMAND, never in clear")
    return host.lower(), entry


class ProfileCommand(Command):
    name = "profile"
    icon = "id"
    group = "settings"
    order = 15
    help = "Identities: switch between work and personal"
    json_capable = True
    description = ("A profile is an identity: git name/email, signing key, ssh key, forge accounts\n"
                   "(tokens read from an env var or a command, never stored), a clone root and rules\n"
                   "telling which repositories it applies to. omg writes a git config file per profile\n"
                   "and includes it in each repository, so plain git commands use the right identity.")
    examples = [
        "omg profile add work --email me@acme.com --name 'Me' --ssh-key ~/.ssh/id_acme \\",
        "    --match 'github.com/acme/**' --root ~/work --forge github.com=me-acme@env:ACME_TOKEN",
        "omg profile add perso --email me@perso.dev --default",
        "omg profile apply tag:work --profile work",
        "omg profile doctor --ssh",
    ]

    def configure(self, parser):
        sub = parser.add_subparsers(dest="action", metavar="ACTION")
        sub.add_parser("ls", help="list the profiles")
        for action in ("add", "set"):
            p = sub.add_parser(action, help=("create" if action == "add" else "change") + " a profile")
            p.add_argument("profile")
            p.add_argument("--email")
            p.add_argument("--name", dest="user_name", help="git user.name")
            p.add_argument("--signing-key", help="ssh public key file or gpg key id")
            p.add_argument("--signing-format", choices=["ssh", "openpgp", "x509"])
            p.add_argument("--ssh-key", help="private key used with ssh remotes")
            p.add_argument("--root", help="where `omg clone` puts repositories of this profile")
            p.add_argument("--match", dest="match_remotes", action="append", metavar="GLOB",
                           help="remote rule, e.g. github.com/acme/** (repeatable)")
            p.add_argument("--match-path", dest="match_paths", action="append", metavar="GLOB",
                           help="path rule, e.g. ~/work/** (repeatable)")
            p.add_argument("--forge", action="append", type=_forge_spec, metavar="HOST=USER[@env:VAR|@cmd:CMD]",
                           help="forge account and where its token comes from (repeatable)")
            p.add_argument("--default", action="store_true", help="use it when no rule matches")
            p.add_argument("--no-apply", action="store_true", help="do not apply to matching repositories")
        p = sub.add_parser("show", help="details of a profile")
        p.add_argument("profile")
        p = sub.add_parser("rm", help="delete a profile (its repositories go back to the global identity)")
        p.add_argument("profile")
        p = sub.add_parser("default", help="show or set the default profile (`none` to unset)")
        p.add_argument("profile", nargs="?")
        p = sub.add_parser("apply", help="apply profiles to repositories (by rule, or --profile)")
        add_selector_arguments(p)
        p.add_argument("--as", dest="as_profile", metavar="PROFILE", help="force this profile")
        p = sub.add_parser("doctor", help="check identities of repositories")
        add_selector_arguments(p)
        p.add_argument("--ssh", action="store_true", help="check ssh keys against the forges")

    def complete(self, ctx, words, current):
        if not words:
            return list(SUBCOMMANDS)
        if words[0] in ("show", "rm", "default", "set") and len(words) == 1:
            return list(ctx.profiles.profiles())
        return None

    # ------------------------------------------------------------------ run
    def run(self, ctx, args):
        action = args.action or "ls"
        service = ctx.profiles
        if action == "ls":
            return {"default": service.default, "profiles": service.profiles(),
                    "usage": self._usage(ctx)}
        if action in ("add", "set"):
            return self._put(ctx, args, create=action == "add")
        if action == "show":
            return {"profile": service.get(args.profile), "default": service.default,
                    "repositories": self._usage(ctx).get(args.profile, [])}
        if action == "rm":
            detached = service.remove(args.profile)
            return {"removed": args.profile, "detached": detached}
        if action == "default":
            if args.profile:
                service.set_default(None if args.profile == "none" else args.profile)
            return {"default": service.default}
        if action == "apply":
            return self._apply(ctx, args)
        if action == "doctor":
            return {"findings": {a: service.diagnose(a, check_ssh=args.ssh) for a in ctx.select(args)}}
        raise SystemExit(2)

    @staticmethod
    def _usage(ctx) -> dict:
        usage = {}
        for alias, repo in ctx.repos.get_repositories().items():
            if repo.get("profile"):
                usage.setdefault(repo["profile"], []).append(alias)
        return usage

    def _put(self, ctx, args, create: bool):
        from omg.core.exceptions import OmgException
        service = ctx.profiles
        existing = service.profiles().get(args.profile)
        if create and existing:
            raise OmgException(f"profile '{args.profile}' exists: change it with `omg profile set {args.profile}`")
        if not create and not existing:
            service.get(args.profile)
        profile = existing or Profile(name=args.profile)
        for field in ("email", "user_name", "signing_key", "signing_format", "ssh_key", "root"):
            value = getattr(args, field)
            if value is not None:
                setattr(profile, field, value)
        for field in ("match_remotes", "match_paths"):
            values = getattr(args, field)
            if values is not None:
                setattr(profile, field, [v for v in values if v])
        for host, account in args.forge or []:
            profile.forges[host] = account
        service.put(profile)
        if args.default or (create and not service.default and not service.profiles().keys() - {profile.name}):
            service.set_default(profile.name)
        applied = []
        if not args.no_apply:
            for alias, repo in ctx.repos.get_repositories().items():
                if repo.get("kind", "local") != "local" or not os.path.isdir(repo["path"]):
                    continue
                owner = repo.get("profile") or (service.by_rules(repo.get("origin", ""), repo["path"]) or Profile("")).name
                if owner == profile.name:
                    service.apply(alias, profile)
                    applied.append(alias)
            ctx.repos.save_repositories()
        return {"profile": profile, "created": create, "applied": applied, "default": service.default}

    def _apply(self, ctx, args):
        service = ctx.profiles
        forced = service.get(args.as_profile) if args.as_profile else None
        applied, skipped = {}, []
        for alias in ctx.select(args):
            repo = ctx.repos.get_repository(alias)
            if repo.get("kind", "local") != "local" or not os.path.isdir(repo["path"]):
                skipped.append(alias)
                continue
            profile = forced or service.resolve(alias, repo)
            if profile is None:
                skipped.append(alias)
                continue
            service.apply(alias, profile)
            applied[alias] = profile.name
        ctx.repos.save_repositories()
        return {"applied": applied, "skipped": skipped}

    # ------------------------------------------------------------------ render
    def render(self, ctx, result):
        if "profiles" in result:
            return self._render_list(result)
        if "findings" in result:
            return self._render_doctor(result)
        if "profile" in result:
            if "created" in result:
                verb = "created" if result["created"] else "updated"
                LOG(f"profile {style(result['profile'].name, fg='mauve', bold=True)} {verb}"
                    + (f", applied to {plural(len(result['applied']), 'repository', 'repositories')}" if result["applied"] else ""),
                    level="success")
                return
            return self._render_profile(result)
        if "removed" in result:
            LOG(f"profile {result['removed']} removed" + (f"; {', '.join(result['detached'])} use the global identity again"
                                                         if result["detached"] else ""), level="success")
            return
        if "applied" in result:
            for alias, name in result["applied"].items():
                print(f"  {style(icon('ok'), fg='green')} {alias} {muted('→')} {style(name, fg='mauve')}")
            if result["skipped"]:
                print(f"  {muted('skipped (no matching profile, virtual or missing): ' + ', '.join(result['skipped']))}")
            return
        if "default" in result:
            print(result["default"] or muted("(no default profile)"))

    @staticmethod
    def _render_list(result):
        profiles = result["profiles"]
        if not profiles:
            LOG("No profile yet. Create one: omg profile add <name> --email <email>", level="info")
            return
        rows = []
        for name, p in profiles.items():
            marker = style("★", fg="yellow") if name == result["default"] else " "
            rows.append([f"{marker} {style(name, fg='mauve', bold=True)}", p.email or muted("—"),
                         ", ".join(p.match_remotes + p.match_paths) or muted("—"),
                         ", ".join(f"{h}:{a.get('user', '')}" for h, a in p.forges.items()) or muted("—"),
                         str(len(result["usage"].get(name, [])))])
        print()
        print(table(["profile", "email", "rules", "forges", "repos"], rows,
                    aligns=["left", "left", "left", "left", "right"]))
        print()

    @staticmethod
    def _render_profile(result):
        p = result["profile"]
        pairs = [("email", p.email), ("name", p.user_name), ("signing", p.signing_key and f"{p.signing_key} ({p.signing_format or 'auto'})"),
                 ("ssh key", p.ssh_key), ("clone root", p.root), ("remote rules", ", ".join(p.match_remotes)),
                 ("path rules", ", ".join(p.match_paths)),
                 ("forges", ", ".join(f"{h} as {a.get('user', '?')} ({'env ' + a['token_env'] if a.get('token_env') else 'cmd' if a.get('token_cmd') else 'no token'})"
                                      for h, a in p.forges.items())),
                 ("git config", p.gitconfig_path()),
                 ("repositories", ", ".join(result["repositories"]))]
        title = f"{icon('id')} {p.name}" + ("  ★ default" if result["default"] == p.name else "")
        print()
        print(panel(key_values([(None, k, v) for k, v in pairs if v]), title=title, width=min(terminal_width(), 100) - 2))
        print()

    @staticmethod
    def _render_doctor(result):
        colors = {"ok": "green", "warning": "yellow", "error": "red", "info": "blue"}
        errors = 0
        for alias, findings in result["findings"].items():
            if not findings:
                continue
            print(f" {style(alias, fg='blue', bold=True)}")
            for level, message in findings:
                errors += level == "error"
                print(f"   {style(icon(level), fg=colors[level])} {message}")
        if errors:
            raise SystemExit(1)


COMMAND = ProfileCommand()
