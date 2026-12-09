"""The repository register (~/.omg/repositories.json).

Schema v2:
    {
      "schema_version": 2,
      "repositories": {
        "<alias>": {"path": str, "origin": str, "author": str, "tags": [str], "icons": [str],
                    "profile": str | null, "kind": "local", "added_at": int}
      }
    }
v1 files (a flat {alias: data} dict) are migrated on first load, and kept as
repositories.v1.json.
"""
import os
import shutil
import time
from typing import Dict, List, Optional

from omg.core import paths, store
from omg.core.exceptions import (InvalidRepositoryDataStructureException,
                                 RepositoryAlreadyExistsException,
                                 RepositoryDoesNotExistsException,
                                 SystemCallErrorException)

SCHEMA_VERSION = 2

REPOSITORY_DEFAULTS = {
    "path": "",
    "origin": "",
    "author": "",
    "tags": [],
    "icons": [],
    "profile": None,
    "kind": "local",
    "added_at": 0,
}
REPOSITORIY_DATA_FIELDS = list(REPOSITORY_DEFAULTS)  # historical name, kept for custom modules

_REPOSITORIES: Optional[Dict[str, dict]] = None


# --------------------------------------------------------------------------- #
# loading / schema
# --------------------------------------------------------------------------- #
def normalize_repository(data: dict) -> dict:
    """Fill missing fields and fix types (tags/icons are always lists)."""
    unknown = set(data) - set(REPOSITORY_DEFAULTS)
    if unknown:
        raise InvalidRepositoryDataStructureException(f"unknown repository fields: {', '.join(sorted(unknown))}")
    normalized = {key: (list(value) if isinstance(value, list) else value) for key, value in REPOSITORY_DEFAULTS.items()}
    for key, value in data.items():
        normalized[key] = value
    for key in ("tags", "icons"):
        normalized[key] = [str(v) for v in (normalized[key] or [])]
    for key in ("origin", "author"):
        normalized[key] = normalized[key] or ""
    if not normalized["path"]:
        raise InvalidRepositoryDataStructureException("a repository needs a path")
    normalized["path"] = os.path.abspath(os.path.expanduser(normalized["path"]))
    return normalized


def migrate(data) -> tuple:
    """Return (repositories, migrated?) from any known on-disk format."""
    if not isinstance(data, dict):
        return {}, True
    if "schema_version" not in data:  # v1: flat dict
        repositories = {alias: normalize_repository({k: v for k, v in repo.items() if k in REPOSITORY_DEFAULTS})
                        for alias, repo in data.items() if isinstance(repo, dict) and repo.get("path")}
        return repositories, True
    if data["schema_version"] > SCHEMA_VERSION:
        raise InvalidRepositoryDataStructureException(
            f"{paths.repositories_path()} was written by a newer omg (schema {data['schema_version']}). Please upgrade omg.")
    return {alias: normalize_repository(repo) for alias, repo in (data.get("repositories") or {}).items()}, False


def _load() -> Dict[str, dict]:
    global _REPOSITORIES
    if _REPOSITORIES is None:
        path = paths.repositories_path()
        raw = store.read_json(path, None)
        repositories, migrated = migrate(raw if raw is not None else {"schema_version": SCHEMA_VERSION})
        _REPOSITORIES = repositories
        if migrated and raw:
            shutil.copyfile(path, os.path.join(os.path.dirname(path), "repositories.v1.json"))
            save_repositories()
    return _REPOSITORIES


def reset() -> None:
    """Forget the cached register (used by tests)."""
    global _REPOSITORIES
    _REPOSITORIES = None


def __getattr__(name: str):
    # backward compatibility: REPOSITORIES used to be a module constant
    if name == "REPOSITORIES":
        return _load()
    if name == "REPOSITORIES_REGISTER_PATH":
        return paths.repositories_path()
    raise AttributeError(name)


# --------------------------------------------------------------------------- #
# queries
# --------------------------------------------------------------------------- #
def get_repositories() -> dict:
    return _load()


def get_repository(repository_name: str) -> dict:
    return _load()[repository_name]


def get_repository_name(repository: dict) -> Optional[str]:
    return next((name for name, candidate in _load().items() if candidate is repository), None)


def resolve(repository_proxy: str) -> Optional[str]:
    """Alias of the repository designated by an alias, or by any path inside it.

    With nested repositories (e.g. a monorepo and one of its submodules) the deepest
    one wins.
    """
    repositories = _load()
    if repository_proxy in repositories:
        return repository_proxy
    target = os.path.realpath(os.path.expanduser(repository_proxy)) + os.sep
    best, best_len = None, -1
    for name, repository in repositories.items():
        root = repository["path"].rstrip(os.sep) + os.sep
        if target.startswith(root) and len(root) > best_len:
            best, best_len = name, len(root)
    return best


def get_repository_from_proxy(repository_proxy: str) -> Optional[dict]:
    name = resolve(repository_proxy)
    return _load()[name] if name else None


def check_repository(repository_proxy: str) -> str:
    """Path of a registered repository designated by its alias or its exact path, if it exists on disk."""
    repositories = _load()
    if repository_proxy in repositories:
        repository_path = repositories[repository_proxy]["path"]
    else:
        repository_path = os.path.abspath(repository_proxy)
        if repository_path not in (data["path"] for data in repositories.values()):
            return ""
    return repository_path if os.path.exists(repository_path) else ""


def missing_repositories() -> List[str]:
    """Registered repositories whose directory no longer exists."""
    return [name for name, data in _load().items() if not os.path.exists(data["path"])]


def get_repositories_filtered(names: List[str], authors: List[str], paths_: List[str],
                              origins: List[str], tags: List[str]) -> List[str]:
    names_set, authors_set = set(names or []), set(authors or [])
    tags_set, paths_set, origins_set = set(tags or []), set(paths_ or []), set(origins or [])

    def matches(name: str, repo: dict) -> bool:
        if names_set and not any(n in name for n in names_set):
            return False
        if authors_set and not any(a in repo["author"] for a in authors_set):
            return False
        if tags_set and tags_set.isdisjoint(repo["tags"]):
            return False
        if paths_set and not any(p in repo["path"] for p in paths_set):
            return False
        if origins_set and not any(o in repo["origin"] for o in origins_set):
            return False
        return True

    return [name for name, repo in _load().items() if matches(name, repo)]


# --------------------------------------------------------------------------- #
# mutations
# --------------------------------------------------------------------------- #
def add_repository(repository_name: str, repository_data: dict) -> dict:
    repositories = _load()
    if repository_name in repositories:
        raise RepositoryAlreadyExistsException(repository_name)
    data = normalize_repository({"added_at": int(time.time()), **repository_data})
    repositories[repository_name] = data
    return data


def update_repository(repository_name: str, repository_data_to_update: dict) -> dict:
    repository = _load()[repository_name]
    for field in repository_data_to_update:
        if field not in REPOSITORY_DEFAULTS:
            raise InvalidRepositoryDataStructureException(field)
    repository.update(normalize_repository({**repository, **repository_data_to_update}))
    return repository


def rename_repository(old_name: str, new_name: str) -> dict:
    repositories = _load()
    if old_name not in repositories:
        raise RepositoryDoesNotExistsException(old_name)
    if new_name in repositories:
        raise RepositoryAlreadyExistsException(new_name)
    repositories[new_name] = repositories.pop(old_name)
    return repositories[new_name]


def forget_repositories(repositories_names: List[str]) -> None:
    repositories = _load()
    if not set(repositories_names) <= set(repositories):
        raise RepositoryDoesNotExistsException(repositories_names)
    for repository_name in repositories_names:
        del repositories[repository_name]


def remove_repositories(repositories_names: List[str]) -> None:
    repositories = _load()
    if not set(repositories_names) <= set(repositories):
        raise RepositoryDoesNotExistsException(repositories_names)
    for repository_name in repositories_names:
        try:
            shutil.rmtree(repositories[repository_name]["path"])
        except OSError:
            raise SystemCallErrorException(f"removal of {repository_name}")


def clean_repositories() -> List[str]:
    """Forget repositories that are no longer on disk. Returns their aliases.

    Not called automatically anymore: an unmounted drive must not wipe the register.
    """
    missing = missing_repositories()
    forget_repositories(missing)
    return missing


def save_repositories() -> dict:
    repositories = _load()
    paths.ensure_home()
    store.write_json(paths.repositories_path(), {
        "schema_version": SCHEMA_VERSION,
        "repositories": dict(sorted(repositories.items())),
    })
    return repositories
