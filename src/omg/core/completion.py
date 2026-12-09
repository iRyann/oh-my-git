"""Shell agnostic completion engine, driven by the command declarations.

Shell scripts (see `omg init`) call `omg autocomplete <cword> <words...>` and get
one candidate per line.
"""
import argparse
from typing import List

GLOBAL_FLAGS = ["--json", "--profile", "--debug", "--no-color", "--version", "--help"]
SELECTOR_PREFIXES = ["tag:", "state:", "profile:", "path:", "name:", "kind:", "author:", "origin:", "@all",
                     "@dirty", "@missing", "@virtual", "@attention"]


def _profiles() -> List[str]:
    try:
        from omg.services.profiles import ProfileService
        return list(ProfileService().profiles())
    except Exception:
        return []


def _selector_values(current: str, repositories: dict) -> List[str]:
    key, _, _ = current.partition(":")
    if key == "tag":
        return [f"tag:{t}" for t in sorted({t for r in repositories.values() for t in r.get("tags", [])})]
    if key == "state":
        from omg.core.selector import STATES
        return [f"state:{s}" for s in STATES]
    if key == "profile":
        return [f"profile:{p}" for p in _profiles()]
    if key == "kind":
        return ["kind:local", "kind:virtual"]
    return []


def complete(words: List[str], cword: int) -> List[str]:
    from omg.core.context import Context
    from omg.modules import get_command, list_commands
    import omg.core.repositories as repositories

    words = list(words) + [""] * max(0, cword + 1 - len(words))
    current = words[cword]
    # skip the program name and global options
    index = 1
    while index < cword and words[index].startswith("--"):
        index += 2 if words[index] == "--profile" else 1
    if cword <= index:
        if words[cword - 1] == "--profile":
            return _profiles()
        if current.startswith("-"):
            return GLOBAL_FLAGS
        return [c.name for c in list_commands(include_hidden=False)]

    try:
        command = get_command(words[index])
    except Exception:
        return []
    parser = command.build_parser()
    previous = words[cword - 1]
    options = {}
    for action in parser._actions:
        for option in action.option_strings:
            options[option] = action

    action = options.get(previous)
    if action is not None and action.nargs != 0:
        if action.choices:
            return [str(c) for c in action.choices]
        if action.dest in ("tags", "tag", "add", "remove") and command.repo_args != "none":
            return sorted({t for r in repositories.get_repositories().values() for t in r.get("tags", [])})
        if action.dest == "profile":
            return _profiles()
        return []
    if current.startswith("-"):
        return sorted(o for o in options if o.startswith("--") or len(o) == 2)

    custom = getattr(command, "complete", None)
    if custom is not None:
        result = custom(Context(), words[index + 1:cword], current)
        if result is not None:
            return result

    registered = repositories.get_repositories()
    positionals = [w for w in words[index + 1:cword] if not w.startswith("-")]
    if command.repo_args == "many":
        if ":" in current:
            return _selector_values(current, registered)
        return list(registered) + SELECTOR_PREFIXES
    if command.repo_args == "one" and not positionals:
        return list(registered)
    return []
