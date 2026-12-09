import argparse
import re
import hashlib
import json
import os
import subprocess
import sys
from typing import Dict, List

import omg.core.repositories
from omg.core import paths, store
from omg.core.exceptions import OmgException, RepositoryDoesNotExistsException
from omg.core.command import Command
from omg.core.tui.colors import style, muted
from omg.core.tui.components import (LOG, LOG_WARNING, REPOSITORY_DOES_NOT_EXIST_MESSAGE, ask, key_values,
                                     panel)

DESCRIPTION = "run a script from .omg/scripts.json"

SCRIPTS_FILE = os.path.join(".omg", "scripts.json")


def load_scripts(repository_path: str) -> Dict[str, str]:
    scripts_file_path = os.path.join(repository_path, SCRIPTS_FILE)
    if not os.path.isfile(scripts_file_path):
        return {}
    try:
        with open(scripts_file_path, "r", encoding="utf-8") as file:
            scripts = json.load(file)
    except json.JSONDecodeError as error:
        raise OmgException(f"{scripts_file_path} is not valid JSON: {error.msg} (line {error.lineno})")
    if not isinstance(scripts, dict) or not all(isinstance(v, str) for v in scripts.values()):
        raise OmgException(f"{scripts_file_path} must map script names to shell commands")
    return scripts


def fingerprint(command: str) -> str:
    return hashlib.sha256(command.encode("utf-8")).hexdigest()


def is_trusted(repository_path: str, script: str, command: str) -> bool:
    trusted = store.read_json(paths.trusted_scripts_path(), {})
    return trusted.get(repository_path, {}).get(script) == fingerprint(command)


def trust(repository_path: str, script: str, command: str) -> None:
    trusted = store.read_json(paths.trusted_scripts_path(), {})
    trusted.setdefault(repository_path, {})[script] = fingerprint(command)
    paths.ensure_home()
    store.write_json(paths.trusted_scripts_path(), trusted)


def detect_scripts(repository_path: str) -> Dict[str, Dict[str, str]]:
    """Scripts by source: .omg/scripts.json, package.json, Makefile, justfile.

    Returns {name: {"command": what runs, "source": file, "content": what to approve}}.
    """
    scripts: Dict[str, Dict[str, str]] = {}

    def add(name, command, source, content):
        scripts.setdefault(name, {"command": command, "source": source, "content": content})

    for name, command in load_scripts(repository_path).items():
        add(name, command, SCRIPTS_FILE, command)

    package_json = os.path.join(repository_path, "package.json")
    if os.path.isfile(package_json):
        try:
            with open(package_json, encoding="utf-8") as file:
                npm_scripts = json.load(file).get("scripts") or {}
            runner = "pnpm" if os.path.exists(os.path.join(repository_path, "pnpm-lock.yaml")) else \
                     "yarn" if os.path.exists(os.path.join(repository_path, "yarn.lock")) else "npm"
            for name, content in npm_scripts.items():
                if isinstance(content, str):
                    add(name, f"{runner} run {shlex_quote(name)}", "package.json", content)
        except (OSError, ValueError, AttributeError):
            pass

    for file_name, runner, pattern in (("Makefile", "make", r"^([A-Za-z0-9][\w.-]*)\s*:(?!=)"),
                                       ("justfile", "just", r"^@?([A-Za-z0-9][\w-]*)(?:\s+[^:=]*)?:(?!=)")):
        path = os.path.join(repository_path, file_name)
        if os.path.isfile(path):
            try:
                content = open(path, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for match in re.finditer(pattern, content, re.M):
                target = match.group(1)
                if target not in (".PHONY",):
                    add(target, f"{runner} {target}", file_name, content)
    return scripts


def shlex_quote(value: str) -> str:
    import shlex
    return shlex.quote(value)


class RunCommand(Command):
    name = "run"
    icon = "run"
    group = "workspace"
    order = 40
    help = "Run a project script"
    description = ("omg run runs a script of a repository, found in .omg/scripts.json, package.json\n"
                   "(npm / yarn / pnpm), a Makefile or a justfile. Without script name, lists them.\n\n"
                   "Scripts come with the repository, so they may have been written by anyone:\n"
                   "omg shows each new or modified script and asks for your approval before running it.")
    examples = ["omg run api", "omg run api test", "omg run api build -y"]
    repo_args = "one"
    json_capable = True

    def configure(self, parser):
        parser.add_argument("repository_alias", metavar="REPO", help="alias or path of the repository")
        parser.add_argument("script", nargs="?", help="the script to run (omit it to list the scripts)")
        parser.add_argument("-y", "--yes", action="store_true", help="run without asking, and remember the approval")
        parser.add_argument("-G", "--global", help=argparse.SUPPRESS, action="store_true")  # never implemented

    def complete(self, ctx, previous, current):
        if not previous:
            return list(ctx.repos.get_repositories())
        alias = ctx.repos.resolve(previous[0])
        return list(detect_scripts(ctx.repos.get_repository(alias)["path"])) if alias else []

    def run(self, ctx, args):
        alias, repository = ctx.repository(args.repository_alias)
        if not os.path.isdir(repository["path"]) or repository.get("kind") == "virtual":
            raise OmgException(f"'{alias}' has no work tree to run scripts in")
        repository_path = repository["path"]
        scripts = detect_scripts(repository_path)
        if not scripts:
            raise OmgException(f"There are no scripts available for the repository '{alias}' "
                               f"(.omg/scripts.json, package.json, Makefile or justfile)")
        if args.script is None:
            return {"alias": alias, "scripts": scripts}
        if args.script not in scripts:
            raise OmgException(f"There are no script named '{args.script}' available for the repository "
                               f"'{alias}'. Available: {', '.join(scripts)}")
        script = scripts[args.script]
        key = f"{script['source']}:{args.script}"
        if not is_trusted(repository_path, key, script["content"]):
            if not args.yes:
                LOG_WARNING(f"The script '{args.script}' ({script['source']}) is new or has changed since you last approved it.")
                print()
                shown = script["content"] if script["source"] != "Makefile" and script["source"] != "justfile" else script["command"]
                lines = [style(shown, fg="text")]
                if script["command"] != shown:
                    lines += ["", muted("runs: ") + style(script["command"], fg="peach")]
                if script["source"] in ("Makefile", "justfile"):
                    lines += [muted(f"(approval covers the whole {script['source']}: any change asks again)")]
                print(panel(lines, title=f"{alias} › {args.script}", color="yellow", title_color="yellow"))
                print()
                try:
                    approved = ask("Run this command?")
                except (EOFError, KeyboardInterrupt):
                    print()
                    sys.exit(1)
                if not approved:
                    LOG(muted("Nothing has been run."))
                    sys.exit(1)
            trust(repository_path, key, script["content"])
        sys.exit(subprocess.run(script["command"], shell=True, cwd=repository_path).returncode)

    def render(self, ctx, result):
        print()
        lines = key_values([(None, name, style(script["command"], fg="subtext1") + muted(f"  {script['source']}"))
                            for name, script in result["scripts"].items()], key_color="peach")
        print(panel(lines, title=f"scripts of {result['alias']}"))
        print()


COMMAND = RunCommand()
