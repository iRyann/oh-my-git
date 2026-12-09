import argparse
import hashlib
import json
import os
import subprocess
import sys
from typing import Dict, List

import omg.core.repositories
from omg.core import paths, store
from omg.core.exceptions import OmgException, RepositoryDoesNotExistsException
from omg.core.tui.argparser import OmgArgumentParser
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


def entrypoint(argv: List[str]) -> None:
    parser = OmgArgumentParser(
        prog='omg run',
        description="omg run allows you to run scripts declared in a repository's .omg/scripts.json.\n\n"
                    "Scripts come with the repository, so they may have been written by anyone:\n"
                    "omg shows each new or modified script and asks for your approval before running it.",
        epilog="See 'omg --help' to get further help")
    parser.add_argument("repository_alias", help="select the repository by its alias", type=str)
    parser.add_argument("script", help="the script to run (omit it to list the available scripts)", nargs="?")
    parser.add_argument("-y", "--yes", help="run without asking, and remember the approval", action="store_true")
    parser.add_argument("-G", "--global", help=argparse.SUPPRESS, action="store_true")  # never implemented
    args = parser.parse_args(argv)

    if not omg.core.repositories.check_repository(args.repository_alias):
        raise RepositoryDoesNotExistsException(REPOSITORY_DOES_NOT_EXIST_MESSAGE(args.repository_alias))

    repository_path = omg.core.repositories.get_repository(args.repository_alias)["path"]
    scripts = load_scripts(repository_path)
    if not scripts:
        raise OmgException(f"There are no scripts available for the repository '{args.repository_alias}' "
                           f"(see {SCRIPTS_FILE})")

    if args.script is None:
        print()
        print(panel(key_values([(None, name, style(command, fg="subtext1")) for name, command in scripts.items()],
                               key_color="peach"),
                    title=f"scripts of {args.repository_alias}", footer=SCRIPTS_FILE))
        print()
        return

    if args.script not in scripts:
        raise OmgException(f"There are no script named '{args.script}' available for the repository "
                           f"'{args.repository_alias}'. Available: {', '.join(scripts)}")

    command = scripts[args.script]
    if not is_trusted(repository_path, args.script, command):
        if not args.yes:
            LOG_WARNING(f"The script '{args.script}' is new or has changed since you last approved it.")
            print()
            print(panel([style(command, fg="text")], title=f"{args.repository_alias} › {args.script}",
                        color="yellow", title_color="yellow"))
            print()
            try:
                approved = ask("Run this command?")
            except (EOFError, KeyboardInterrupt):
                print()
                sys.exit(1)
            if not approved:
                LOG(muted("Nothing has been run."))
                sys.exit(1)
        trust(repository_path, args.script, command)

    sys.exit(subprocess.run(command, shell=True, cwd=repository_path).returncode)
