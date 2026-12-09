import os
import re
import shlex
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Tuple


def call(args: List[str], repository_path: str = None) -> int:
    """Run git interactively (output goes straight to the terminal), without a shell."""
    command = ["git"] + (["-C", repository_path] if repository_path else []) + list(args)
    try:
        return subprocess.run(command).returncode
    except OSError:
        return 127


def exec(command: str, repository_path: str = None, capture: bool = False) -> Tuple[Optional[int], str]:
    """Legacy API kept for custom modules: run `git <command>` where command is a string.

    The string is split with shlex (no shell involved, so no injection through it).
    Returns (None, output) on success, like os.popen().close() did, (code, output) otherwise.
    """
    args = shlex.split(command)
    if capture:
        code, out, _ = run(args, repository_path, timeout=None)
        return (code or None), out
    return (call(args, repository_path) or None), ""


def run(args: List[str], repository_path: str = None, timeout: Optional[float] = 15) -> Tuple[int, str, str]:
    """Run git without a shell and capture everything. Returns (code, stdout, stderr)."""
    command = ["git"]
    if repository_path:
        command += ["-C", repository_path]
    command += args
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                timeout=timeout, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C"})
        return result.returncode, result.stdout, result.stderr
    except (OSError, subprocess.TimeoutExpired) as error:
        return 1, "", str(error)


def _out(args: List[str], repository_path: str) -> str:
    code, out, _ = run(args, repository_path)
    return out.strip() if code == 0 else ""


def get_author(repository_path: str) -> str:
    authors = _out(["log", "--reverse", "--format=%an"], repository_path).split("\n")
    if authors and authors[0]:
        return authors[0]
    return _out(["config", "user.name"], repository_path)


def get_origin(repository_path: str) -> str:
    return _out(["remote", "get-url", "origin"], repository_path)


# --------------------------------------------------------------------------- #
# status
# --------------------------------------------------------------------------- #
@dataclass
class Commit:
    hash: str
    subject: str
    author: str
    timestamp: int


@dataclass
class RepositoryStatus:
    exists: bool = True
    is_git: bool = True
    virtual: bool = False
    branch: str = ""
    detached: bool = False
    upstream: str = ""
    ahead: int = 0
    behind: int = 0
    staged: int = 0
    modified: int = 0
    deleted: int = 0
    untracked: int = 0
    conflicts: int = 0
    stashes: int = 0
    last_commit: Optional[Commit] = None
    error: str = ""

    def to_json(self) -> dict:
        data = {name: getattr(self, name) for name in self.__dataclass_fields__}
        data["state"] = self.state
        data["changes"] = self.changes
        return data

    @property
    def changes(self) -> int:
        return self.staged + self.modified + self.deleted + self.untracked + self.conflicts

    @property
    def dirty(self) -> bool:
        return self.changes > 0

    @property
    def healthy(self) -> bool:
        return self.exists and self.is_git and not self.error

    @property
    def state(self) -> str:
        """One of: missing, virtual, error, conflict, dirty, diverged, ahead, behind, clean."""
        if not self.exists:
            return "missing"
        if self.virtual and not self.error:
            return "virtual"
        if not self.is_git or self.error:
            return "error"
        if self.conflicts:
            return "conflict"
        if self.dirty:
            return "dirty"
        if self.ahead and self.behind:
            return "diverged"
        if self.ahead:
            return "ahead"
        if self.behind:
            return "behind"
        return "clean"


def _parse_status(output: str, status: RepositoryStatus) -> None:
    for line in output.splitlines():
        if line.startswith("# branch.head "):
            head = line[len("# branch.head "):]
            status.detached = head == "(detached)"
            status.branch = head
        elif line.startswith("# branch.oid ") and status.detached:
            status.branch = line[len("# branch.oid "):][:7]
        elif line.startswith("# branch.upstream "):
            status.upstream = line[len("# branch.upstream "):]
        elif line.startswith("# branch.ab "):
            ahead, behind = line[len("# branch.ab "):].split()
            status.ahead, status.behind = int(ahead), abs(int(behind))
        elif line.startswith("# stash "):
            status.stashes = int(line[len("# stash "):])
        elif line.startswith(("1 ", "2 ")):
            xy = line[2:4]
            if xy[0] != ".":
                status.staged += 1
            if xy[1] == "D":
                status.deleted += 1
            elif xy[1] != ".":
                status.modified += 1
        elif line.startswith("u "):
            status.conflicts += 1
        elif line.startswith("? "):
            status.untracked += 1
    if status.detached and status.branch == "(detached)":
        status.branch = "detached"


def get_status(repository_path: str) -> RepositoryStatus:
    status = RepositoryStatus()
    if not os.path.isdir(repository_path):
        status.exists = False
        return status

    code, out, err = run(["status", "--porcelain=v2", "--branch", "--show-stash"], repository_path)
    if code != 0 and "show-stash" in err:  # git < 2.35
        code, out, err = run(["status", "--porcelain=v2", "--branch"], repository_path)
    if code != 0:
        status.is_git = "not a git repository" not in err
        status.error = err.strip().split("\n")[-1] if err.strip() else "git status failed"
        return status
    _parse_status(out, status)
    commits = get_commits(repository_path, 1)
    status.last_commit = commits[0] if commits else None
    return status


def get_virtual_status(repository_path: str) -> RepositoryStatus:
    """Status of a virtual repository (a bare partial clone): no work tree, only history."""
    status = RepositoryStatus(virtual=True)
    if not os.path.isdir(repository_path):
        status.exists = False
        return status
    status.branch = _out(["symbolic-ref", "--short", "HEAD"], repository_path) or "HEAD"
    commits = get_commits(repository_path, 1)
    status.last_commit = commits[0] if commits else None
    if not commits:
        status.error = "empty or unreadable virtual repository"
    return status


def get_statuses(paths: Iterable[str], workers: int = 16) -> Dict[str, RepositoryStatus]:
    paths = list(dict.fromkeys(paths))
    if not paths:
        return {}
    with ThreadPoolExecutor(max_workers=min(workers, len(paths))) as pool:
        return dict(zip(paths, pool.map(get_status, paths)))


def get_commits(repository_path: str, count: int = 5) -> List[Commit]:
    out = _out(["log", f"-{count}", "--format=%h%x1f%s%x1f%an%x1f%ct"], repository_path)
    commits = []
    for line in out.splitlines():
        parts = line.split("\x1f")
        if len(parts) == 4:
            commits.append(Commit(parts[0], parts[1], parts[2], int(parts[3] or 0)))
    return commits


def web_url(origin: str) -> str:
    """Browser URL of a remote: git@host:owner/repo.git and ssh:// forms become https://host/owner/repo."""
    origin = (origin or "").strip()
    match = re.match(r"^(?:ssh://)?(?:[\w.-]+@)?([\w.-]+)[:/](?!/)(.+?)(?:\.git)?/?$", origin)
    if origin.startswith(("http://", "https://")):
        return origin[:-4] if origin.endswith(".git") else origin
    if match and not origin.startswith(("file:", "/")):
        host, repo_path = match.groups()
        return f"https://{host}/{repo_path.lstrip('/')}"
    return origin


def get_head(repository_path: str) -> str:
    return _out(["rev-parse", "HEAD"], repository_path)


def count_commits(repository_path: str, revision_range: str = "HEAD") -> int:
    out = _out(["rev-list", "--count", revision_range], repository_path)
    return int(out) if out.isdigit() else 0


def get_latest_tag(repository_path: str) -> Tuple[str, int]:
    """Latest reachable tag (a.k.a. release) and its date."""
    tag = _out(["describe", "--tags", "--abbrev=0"], repository_path)
    if not tag:
        return "", 0
    timestamp = _out(["log", "-1", "--format=%ct", tag], repository_path)
    return tag, int(timestamp) if timestamp.isdigit() else 0


def get_contributors(repository_path: str) -> List[Tuple[str, int]]:
    out = _out(["shortlog", "-sn", "--no-merges", "HEAD"], repository_path)
    contributors = []
    for line in out.splitlines():
        count, _, name = line.strip().partition("\t")
        if count.isdigit():
            contributors.append((name, int(count)))
    return contributors


# extension -> language (kept short on purpose, the most common ones)
LANGUAGES = {
    "py": "Python", "js": "JavaScript", "mjs": "JavaScript", "cjs": "JavaScript", "jsx": "JavaScript",
    "ts": "TypeScript", "tsx": "TypeScript", "go": "Go", "rs": "Rust", "c": "C", "h": "C",
    "cpp": "C++", "cc": "C++", "hpp": "C++", "cs": "C#", "java": "Java", "kt": "Kotlin",
    "swift": "Swift", "rb": "Ruby", "php": "PHP", "lua": "Lua", "sh": "Shell", "bash": "Shell",
    "zsh": "Shell", "fish": "Shell", "html": "HTML", "css": "CSS", "scss": "CSS", "vue": "Vue",
    "svelte": "Svelte", "dart": "Dart", "scala": "Scala", "hs": "Haskell", "ex": "Elixir",
    "exs": "Elixir", "erl": "Erlang", "clj": "Clojure", "ml": "OCaml", "r": "R", "jl": "Julia",
    "zig": "Zig", "nix": "Nix", "vim": "Vim script", "el": "Emacs Lisp", "sql": "SQL",
    "ipynb": "Jupyter", "tex": "TeX", "md": "Markdown", "m": "Objective-C", "pl": "Perl",
}


def get_languages(repository_path: str, top: int = 5, virtual: bool = False) -> List[Tuple[str, float]]:
    """Language breakdown by number of tracked files (ignores docs/config when code exists)."""
    args = ["ls-tree", "-r", "--name-only", "HEAD"] if virtual else ["ls-files"]
    out = _out(args, repository_path)
    counter: Counter = Counter()
    for path in out.splitlines():
        ext = path.rsplit(".", 1)[-1].lower() if "." in os.path.basename(path) else ""
        language = LANGUAGES.get(ext)
        if language:
            counter[language] += 1
    if len(counter) > 1 and "Markdown" in counter:
        del counter["Markdown"]
    total = sum(counter.values())
    if not total:
        return []
    ranked = [(language, count / total) for language, count in counter.most_common()]
    if len(ranked) > top:
        ranked = ranked[:top - 1] + [("Other", sum(ratio for _, ratio in ranked[top - 1:]))]
    return ranked


def get_readme_summary(repository_path: str) -> Tuple[str, str]:
    """Return (readme file name, first meaningful sentence)."""
    try:
        candidates = sorted(name for name in os.listdir(repository_path) if name.lower().startswith("readme"))
    except OSError:
        return "", ""
    if not candidates:
        return "", ""
    name = candidates[0]
    try:
        with open(os.path.join(repository_path, name), "r", errors="replace") as readme:
            content = readme.read(16384)
    except OSError:
        return name, ""
    in_code = False
    for raw in content.splitlines():
        line = raw.strip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not line or line.startswith(("#", "![", "[!", "<", "---", "===", "|", "[![")):
            continue
        line = line.lstrip("> *-").strip()
        if len(line) < 3:
            continue
        # strip basic markdown
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)
        line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)
        line = re.sub(r"[*_`]{1,2}", "", line).strip()
        if line:
            return name, line
    return name, ""
