"""fetch / pull / exec across repositories, in parallel."""
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

import omg.core.git as git
import omg.core.repositories as repositories
from omg.core import hooks

DEFAULT_JOBS = 8


@dataclass
class Outcome:
    alias: str
    state: str                  # updated | uptodate | skipped | failed | ok
    message: str = ""
    new_commits: int = 0
    before: str = ""
    after: str = ""
    output: str = ""
    returncode: int = 0
    duration: float = 0.0


def parallel(aliases: List[str], work: Callable[[str], Outcome], jobs: int = DEFAULT_JOBS,
             on_done: Callable[[Outcome], None] = None) -> List[Outcome]:
    """Run `work` for each alias with `jobs` workers; results keep the input order."""
    results: Dict[str, Outcome] = {}
    if not aliases:
        return []
    with ThreadPoolExecutor(max_workers=max(1, min(jobs, len(aliases)))) as pool:
        futures = {pool.submit(_timed, work, alias): alias for alias in aliases}
        for future in _as_completed(futures):
            outcome = future.result()
            results[outcome.alias] = outcome
            if on_done:
                on_done(outcome)
    return [results[a] for a in aliases]


def _as_completed(futures):
    from concurrent.futures import as_completed
    return as_completed(futures)


def _timed(work, alias) -> Outcome:
    started = time.perf_counter()
    try:
        outcome = work(alias)
    except Exception as error:  # one broken repository must not stop the others
        outcome = Outcome(alias, "failed", str(error))
    outcome.duration = time.perf_counter() - started
    return outcome


def _first_error(out: str, err: str) -> str:
    lines = [l.strip() for l in (err or out).splitlines() if l.strip()]
    return next((l for l in lines if l.lower().startswith(("fatal", "error"))), lines[-1] if lines else "git failed")


def has_upstream(path: str) -> bool:
    return git.run(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], path)[0] == 0


# --------------------------------------------------------------------------- #
# operations
# --------------------------------------------------------------------------- #
def fetch_one(alias: str) -> Outcome:
    repository = repositories.get_repository(alias)
    path = repository["path"]
    if not os.path.isdir(path):
        return Outcome(alias, "failed", "not found on disk")
    if repository.get("kind") == "virtual":
        from omg.services.vfs import refresh_virtual
        return refresh_virtual(alias, repository)
    if not git.run(["remote"], path)[1].strip():
        return Outcome(alias, "skipped", "no remote")
    behind_before = git.get_status(path).behind
    code, out, err = git.run(["fetch", "--all", "--prune", "--quiet"], path, timeout=300)
    if code != 0:
        return Outcome(alias, "failed", _first_error(out, err))
    behind = git.get_status(path).behind
    hooks.emit("post_fetch", alias=alias, path=path)
    if behind > behind_before:
        return Outcome(alias, "updated", f"{behind} commit{'s' if behind > 1 else ''} to pull", new_commits=behind)
    return Outcome(alias, "uptodate", "nothing new")


def pull_one(alias: str, rebase: bool = False) -> Outcome:
    repository = repositories.get_repository(alias)
    path = repository["path"]
    if not os.path.isdir(path):
        return Outcome(alias, "failed", "not found on disk")
    if repository.get("kind") == "virtual":
        from omg.services.vfs import refresh_virtual
        return refresh_virtual(alias, repository)
    if not has_upstream(path):
        return Outcome(alias, "skipped", "no upstream branch")
    hooks.emit("pre_pull", alias=alias, path=path)
    before = git.get_head(path)
    code, out, err = git.run(["pull", "--rebase" if rebase else "--ff-only"], path, timeout=300)
    after = git.get_head(path)
    if code != 0:
        return Outcome(alias, "failed", _first_error(out, err), output=out + err)
    hooks.emit("post_pull", alias=alias, path=path, before=before, after=after)
    if before and before != after:
        count = git.count_commits(path, f"{before}..{after}")
        return Outcome(alias, "updated", f"{count} new commit{'s' if count != 1 else ''}", new_commits=count,
                       before=before, after=after)
    return Outcome(alias, "uptodate", "already up to date")


def exec_one(alias: str, command: List[str], shell: bool = False, timeout: Optional[float] = None) -> Outcome:
    repository = repositories.get_repository(alias)
    path = repository["path"]
    if repository.get("kind") == "virtual":
        return Outcome(alias, "skipped", "virtual repository (no work tree)")
    if not os.path.isdir(path):
        return Outcome(alias, "failed", "not found on disk")
    env = {**os.environ, "OMG_REPO": alias, "OMG_PATH": path}
    try:
        result = subprocess.run(command if not shell else " ".join(command), shell=shell, cwd=path, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout,
                                stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return Outcome(alias, "failed", f"command not found: {command[0]}", returncode=127)
    except subprocess.TimeoutExpired:
        return Outcome(alias, "failed", "timed out", returncode=124)
    return Outcome(alias, "ok" if result.returncode == 0 else "failed",
                   "" if result.returncode == 0 else f"exit code {result.returncode}",
                   output=result.stdout, returncode=result.returncode)


def fetch(aliases, jobs=DEFAULT_JOBS, on_done=None) -> List[Outcome]:
    return parallel(aliases, fetch_one, jobs, on_done)


def pull(aliases, rebase=False, jobs=DEFAULT_JOBS, on_done=None) -> List[Outcome]:
    return parallel(aliases, lambda alias: pull_one(alias, rebase), jobs, on_done)


def exec_many(aliases, command, shell=False, jobs=DEFAULT_JOBS, on_done=None, timeout=None) -> List[Outcome]:
    return parallel(aliases, lambda alias: exec_one(alias, command, shell, timeout), jobs, on_done)


# --------------------------------------------------------------------------- #
# unpushed work
# --------------------------------------------------------------------------- #
@dataclass
class UnpushedReport:
    alias: str
    branches_without_upstream: List[str] = field(default_factory=list)
    branches_ahead: Dict[str, int] = field(default_factory=dict)
    stashes: int = 0
    uncommitted: int = 0
    no_remote: bool = False

    @property
    def empty(self) -> bool:
        return not (self.branches_without_upstream or self.branches_ahead or self.stashes or self.uncommitted
                    or self.no_remote)


def unpushed_one(alias: str) -> UnpushedReport:
    repository = repositories.get_repository(alias)
    path = repository["path"]
    report = UnpushedReport(alias)
    if repository.get("kind") == "virtual" or not os.path.isdir(path):
        return report
    report.no_remote = not git.run(["remote"], path)[1].strip()
    code, out, _ = git.run(["for-each-ref", "refs/heads", "--format=%(refname:short)\x1f%(upstream:short)\x1f%(upstream:track)"], path)
    for line in out.splitlines():
        branch, upstream, track = (line.split("\x1f") + ["", ""])[:3]
        if not upstream:
            if git.count_commits(path, branch) and not report.no_remote:
                report.branches_without_upstream.append(branch)
        elif "ahead" in track:
            ahead = int(track.split("ahead ")[1].split(",")[0].rstrip("]"))
            report.branches_ahead[branch] = ahead
    status = git.get_status(path)
    report.stashes, report.uncommitted = status.stashes, status.changes
    return report
