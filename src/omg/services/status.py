"""Git status of registered repositories (local and virtual), computed in parallel."""
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Iterable

import omg.core.git as git
import omg.core.repositories as repositories


def status_of(repository: dict) -> git.RepositoryStatus:
    if repository.get("kind") == "virtual":
        return git.get_virtual_status(repository["path"])
    return git.get_status(repository["path"])


def statuses(aliases: Iterable[str], workers: int = 16) -> Dict[str, git.RepositoryStatus]:
    aliases = list(aliases)
    if not aliases:
        return {}
    registered = repositories.get_repositories()
    with ThreadPoolExecutor(max_workers=min(workers, len(aliases))) as pool:
        return dict(zip(aliases, pool.map(lambda alias: status_of(registered[alias]), aliases)))


def states(aliases: Iterable[str]) -> Dict[str, str]:
    return {alias: status.state for alias, status in statuses(aliases).items()}
