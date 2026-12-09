"""One way to designate repositories, shared by every command.

    omg pull api web                    aliases (or globs: 'api-*')
    omg pull tag:work state:behind      filters, combined with AND
    omg exec tag:work tag:perso -- ...  the same key twice means OR
    omg list tag:!archive               '!' negates
    omg rm @missing                     shortcuts: @all, @missing, @dirty, @virtual

Filters: name, tag, path, profile, state, author, origin, kind.
Classic options (-t, -p, ...) are translated to these tokens.
"""
import fnmatch
import os
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from omg.core.exceptions import OmgException

KEYS = ("name", "tag", "path", "profile", "state", "author", "origin", "kind")
SHORTCUTS = {
    "@all": [],
    "@missing": ["state:missing"],
    "@dirty": ["state:dirty"],
    "@virtual": ["kind:virtual"],
    "@attention": ["state:!clean", "state:!missing"],
}
STATES = ("clean", "dirty", "ahead", "behind", "diverged", "conflict", "error", "missing", "virtual")


class SelectorError(OmgException):
    pass


@dataclass
class Selector:
    names: List[str] = field(default_factory=list)           # aliases / globs (union)
    filters: Dict[str, List[str]] = field(default_factory=dict)  # key -> values (OR), keys AND'ed
    everything: bool = False

    @property
    def empty(self) -> bool:
        return not self.names and not self.filters and not self.everything

    @property
    def needs_status(self) -> bool:
        return "state" in self.filters

    @classmethod
    def parse(cls, tokens: List[str]) -> "Selector":
        selector = cls()
        pending = list(tokens or [])
        while pending:
            token = pending.pop(0).strip()
            if not token:
                continue
            if token in SHORTCUTS:
                selector.everything = True
                pending[:0] = SHORTCUTS[token]
                continue
            if token.startswith("@"):
                raise SelectorError(f"unknown shortcut '{token}' (known: {', '.join(SHORTCUTS)})")
            key, sep, value = token.partition(":")
            if sep and key in KEYS:
                if key == "state" and value.lstrip("!") not in STATES:
                    raise SelectorError(f"unknown state '{value}' (known: {', '.join(STATES)})")
                selector.filters.setdefault(key, []).append(value)
            else:
                selector.names.append(token)
        return selector

    # ------------------------------------------------------------------ matching
    @staticmethod
    def _match_value(key: str, wanted: str, name: str, repo: dict, state: Optional[str]) -> bool:
        if key == "name":
            return fnmatch.fnmatchcase(name, wanted) or wanted in name
        if key == "tag":
            return wanted in repo.get("tags", [])
        if key == "path":
            root = os.path.realpath(os.path.expanduser(wanted)).rstrip(os.sep) + os.sep
            return (repo["path"].rstrip(os.sep) + os.sep).startswith(root)
        if key == "profile":
            return (repo.get("profile") or "") == wanted
        if key == "state":
            return state == wanted
        if key == "author":
            return wanted.lower() in (repo.get("author") or "").lower()
        if key == "origin":
            return wanted in (repo.get("origin") or "")
        if key == "kind":
            return repo.get("kind", "local") == wanted
        return False

    def matches(self, name: str, repo: dict, state: Optional[str] = None) -> bool:
        for key, values in self.filters.items():
            positives = [v for v in values if not v.startswith("!")]
            negatives = [v[1:] for v in values if v.startswith("!")]
            if positives and not any(self._match_value(key, v, name, repo, state) for v in positives):
                return False
            if any(self._match_value(key, v, name, repo, state) for v in negatives):
                return False
        return True

    def select(self, repositories: Dict[str, dict], state_of: Callable[[List[str]], Dict[str, str]] = None,
               default_all: bool = True) -> List[str]:
        """Aliases matching the selector, in register order."""
        if self.names:
            candidates = []
            for pattern in self.names:
                matched = [n for n in repositories if fnmatch.fnmatchcase(n, pattern)] if any(
                    c in pattern for c in "*?[") else ([pattern] if pattern in repositories else [])
                if not matched:
                    from omg.core.tui.components import REPOSITORY_DOES_NOT_EXIST_MESSAGE
                    raise SelectorError(REPOSITORY_DOES_NOT_EXIST_MESSAGE(pattern))
                candidates += [m for m in matched if m not in candidates]
        elif self.filters or self.everything or default_all:
            candidates = list(repositories)
        else:
            return []
        states = state_of(candidates) if (self.needs_status and state_of) else {}
        return [n for n in candidates if self.matches(n, repositories[n], states.get(n))]


# --------------------------------------------------------------------------- #
# argparse integration
# --------------------------------------------------------------------------- #
def add_selector_arguments(parser, positional_help: str = None, tags: bool = True, path: bool = True) -> None:
    parser.add_argument("targets", nargs="*", metavar="REPO",
                        help=positional_help or "aliases, globs or filters such as tag:work state:dirty @all")
    if tags:
        parser.add_argument("-t", "--tags", nargs="*", help="select repositories having one of these tags")
    if path:
        parser.add_argument("-p", "--path", help="select repositories located under this path")
    parser.add_argument("-A", "--all", action="store_true", help="select every repository")


def selector_from_args(args) -> Selector:
    tokens = list(getattr(args, "targets", None) or [])
    for tag in getattr(args, "tags", None) or []:
        tokens.append(f"tag:{tag}")
    if getattr(args, "path", None):
        tokens.append(f"path:{args.path}")
    if getattr(args, "all", False):
        tokens.append("@all")
    return Selector.parse(tokens)
