"""Virtual repositories: browse a repository without checking it out.

Default backend: a bare *partial clone* (`git clone --bare --filter=blob:none --depth=1`)
kept in $OMG_HOME/cache/<host>/<owner>/<repo>.git. The whole tree is local (a few KB to a
few MB), file contents are downloaded by git itself, one at a time, when they are read.
It works with every forge and uses git's authentication, so identity profiles apply.

Optional backend for GitHub/GitLab: their REST API (`--backend api`), with blobs cached by
sha in $OMG_HOME/cache/blobs (content addressed: never stale).

The same interface also serves regular repositories (it then reads the committed tree),
so `omg cat api:README.md` works for any registered repository.
"""
import hashlib
import os
import posixpath
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional

import omg.core.git as git
import omg.core.repositories as repositories
from omg.core import hooks, paths
from omg.core.exceptions import OmgException


@dataclass
class Entry:
    name: str
    path: str
    type: str          # "tree" | "blob" | "commit" (submodule)
    sha: str
    mode: str = ""

    @property
    def is_dir(self) -> bool:
        return self.type == "tree"


def clean(path: str) -> str:
    """Normalize a path inside a repository ('' is the root)."""
    path = posixpath.normpath("/" + (path or "").strip()).lstrip("/")
    return "" if path == "." else path


# --------------------------------------------------------------------------- #
# sources
# --------------------------------------------------------------------------- #
class PartialCloneSource:
    """Reads trees and blobs through git (lazy fetching in partial clones)."""

    def __init__(self, repository_path: str, ref: str = "HEAD"):
        self.repository_path = repository_path
        self.ref = ref
        self._sha = None
        self._listing: Dict[str, List[Entry]] = {}

    @property
    def sha(self) -> str:
        if self._sha is None:
            code, out, err = git.run(["rev-parse", "--verify", f"{self.ref}^{{commit}}"], self.repository_path)
            if code != 0:
                raise OmgException(f"cannot read {self.ref}: {err.strip() or 'empty repository'}")
            self._sha = out.strip()
        return self._sha

    def list(self, path: str = "") -> List[Entry]:
        path = clean(path)
        if path in self._listing:
            return self._listing[path]
        treeish = f"{self.sha}:{path}" if path else self.sha
        code, out, err = git.run(["ls-tree", "-z", treeish], self.repository_path, timeout=120)
        if code != 0:
            raise OmgException(f"'{path or '/'}' is not a directory")
        entries = []
        for record in out.split("\0"):
            if not record:
                continue
            meta, name = record.split("\t", 1)
            mode, kind, sha = meta.split()
            entries.append(Entry(name, posixpath.join(path, name) if path else name, kind, sha, mode))
        entries.sort(key=lambda e: (not e.is_dir, e.name.lower()))
        self._listing[path] = entries
        return entries

    def all_paths(self) -> List[str]:
        """Every file path (trees only: nothing is downloaded)."""
        code, out, _ = git.run(["ls-tree", "-r", "-z", "--name-only", self.sha], self.repository_path, timeout=300)
        return [p for p in out.split("\0") if p]

    def entry(self, path: str) -> Optional[Entry]:
        path = clean(path)
        if not path:
            return Entry("", "", "tree", self.sha)
        parent, name = posixpath.split(path)
        try:
            return next((e for e in self.list(parent) if e.name == name), None)
        except OmgException:
            return None

    def read(self, path: str) -> bytes:
        entry = self.entry(path)
        if entry is None:
            raise OmgException(f"'{path}' does not exist")
        if entry.is_dir:
            raise OmgException(f"'{path}' is a directory")
        result = subprocess.run(["git", "-C", self.repository_path, "cat-file", "blob", entry.sha],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
        if result.returncode != 0:
            raise OmgException(f"cannot read '{path}': {result.stderr.decode(errors='replace').strip()}")
        return result.stdout

    def log(self, count: int = 10):
        return git.get_commits(self.repository_path, count)


class ApiSource(PartialCloneSource):
    """GitHub / GitLab REST API: the whole tree in one call, blobs cached by sha."""

    def __init__(self, forge, remote_path: str, ref: str):
        self.forge = forge
        self.remote_path = remote_path
        self.ref = ref
        self._sha = ref
        self._listing = {}
        tree = forge.tree(remote_path, ref)
        for item in tree:
            parent, name = posixpath.split(item["path"])
            self._listing.setdefault(parent, []).append(Entry(name, item["path"], item["type"], item["sha"]))
            if item["type"] == "tree":
                self._listing.setdefault(item["path"], [])
        self._listing.setdefault("", [])
        for entries in self._listing.values():
            entries.sort(key=lambda e: (not e.is_dir, e.name.lower()))

    def list(self, path: str = "") -> List[Entry]:
        path = clean(path)
        if path not in self._listing:
            raise OmgException(f"'{path or '/'}' is not a directory")
        return self._listing[path]

    def all_paths(self) -> List[str]:
        return sorted(e.path for entries in self._listing.values() for e in entries if not e.is_dir)

    def read(self, path: str) -> bytes:
        entry = self.entry(path)
        if entry is None or entry.is_dir:
            raise OmgException(f"'{path}' is not a file")
        cache = os.path.join(paths.omg_home(), "cache", "blobs", entry.sha[:2], entry.sha)
        if os.path.isfile(cache):
            with open(cache, "rb") as file:
                return file.read()
        data = self.forge.blob(self.remote_path, entry.sha)
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        with open(cache + ".tmp", "wb") as file:
            file.write(data)
        os.replace(cache + ".tmp", cache)
        return data

    def log(self, count: int = 10):
        return []


# --------------------------------------------------------------------------- #
def refresh_virtual(alias: str, repository: dict):
    """Fetch the latest commit of a virtual repository (used by omg fetch / pull)."""
    from omg.services.sync import Outcome
    path = repository["path"]
    branch = git.run(["symbolic-ref", "--short", "HEAD"], path)[1].strip() or "main"
    before = git.get_head(path)
    code, out, err = git.run(["fetch", "--depth=1", "--filter=blob:none", "origin",
                              f"+refs/heads/{branch}:refs/heads/{branch}"], path, timeout=300)
    if code != 0:
        return Outcome(alias, "failed", (err or out).strip().splitlines()[-1] if (err or out).strip() else "fetch failed")
    after = git.get_head(path)
    if before != after:
        return Outcome(alias, "updated", "virtual view refreshed", new_commits=1, before=before, after=after)
    return Outcome(alias, "uptodate", "virtual view up to date")


class VirtualRepositoryService:
    def __init__(self, ctx):
        self.ctx = ctx

    def cache_path(self, url: str) -> str:
        ref = self.ctx.forges.parse(url)
        if ref.host:
            return os.path.join(paths.omg_home(), "cache", ref.host, *ref.owner.split("/"), f"{ref.name}.git")
        digest = hashlib.sha1(url.encode()).hexdigest()[:12]
        return os.path.join(paths.omg_home(), "cache", "other", f"{ref.name}-{digest}.git")

    def create(self, alias: str, url: str, profile=None, tags=None) -> dict:
        destination = self.cache_path(url)
        if os.path.exists(destination):
            shutil.rmtree(destination)
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        options = profile.git_options() if profile else []
        code = git.call(options + ["clone", "--bare", "--filter=blob:none", "--depth=1", "--", url, destination])
        if code != 0:
            raise OmgException(f"could not create the virtual repository from {url}")
        data = repositories.add_repository(alias, {
            "path": destination, "origin": url, "kind": "virtual", "tags": list(tags or []),
            "author": "", "profile": profile.name if profile else None,
        })
        repositories.save_repositories()
        hooks.emit("post_clone", alias=alias, path=destination, origin=url, virtual=True)
        return data

    def source(self, alias: str, backend: str = None) -> PartialCloneSource:
        repository = repositories.get_repository(alias)
        backend = backend or self.ctx.config.get_config("virtual-backend") or "git"
        if backend == "api":
            ref = self.ctx.forges.parse(repository.get("origin", ""))
            forge = self.ctx.forges.forge_for(ref.host, alias)
            branch = "HEAD"
            if repository.get("kind") == "virtual":
                branch = git.run(["symbolic-ref", "--short", "HEAD"], repository["path"])[1].strip() or "HEAD"
            return ApiSource(forge, ref.path, branch)
        if not os.path.isdir(repository["path"]):
            raise OmgException(f"{repository['path']} does not exist")
        return PartialCloneSource(repository["path"])

    def materialize(self, alias: str, sparse: List[str] = (), destination: str = None, quiet_stdout: bool = False,
                    keep_cache: bool = False) -> dict:
        """Turn a virtual repository into a real work tree (optionally a sparse one)."""
        from omg.commands.clone import default_destination
        repository = repositories.get_repository(alias)
        if repository.get("kind") != "virtual":
            raise OmgException(f"{alias} is not virtual")
        remote = self.ctx.forges.parse(repository["origin"])
        profile = self.ctx.profiles.resolve(alias, repository)
        destination = os.path.abspath(destination or default_destination(self.ctx, remote, profile))
        if os.path.exists(destination) and os.listdir(destination):
            raise OmgException(f"{destination} already exists and is not empty")
        options = profile.git_options() if profile else []
        clone = options + ["clone", "--filter=blob:none"] + (["--sparse"] if sparse else []) + ["--", repository["origin"], destination]
        stdout = sys.stderr if quiet_stdout else None
        if subprocess.run(["git", *clone], stdout=stdout).returncode != 0:
            raise OmgException(f"could not materialize {alias}")
        if sparse:
            code, _, err = git.run(["sparse-checkout", "set", "--cone", *[clean(d) for d in sparse]], destination, timeout=600)
            if code != 0:
                raise OmgException(f"sparse checkout failed: {err.strip()}")
        cache = repository["path"]
        repositories.update_repository(alias, {"path": os.path.realpath(destination), "kind": "local",
                                               "author": git.get_author(destination)})
        if repository.get("profile"):
            self.ctx.profiles.apply(alias)
        repositories.save_repositories()
        if not keep_cache and cache.startswith(os.path.join(paths.omg_home(), "cache")):
            shutil.rmtree(cache, ignore_errors=True)
        hooks.emit("post_materialize", alias=alias, path=destination, sparse=list(sparse))
        return repositories.get_repository(alias)


# --------------------------------------------------------------------------- #
def split_target(ctx, spec: str = None):
    """'alias:path', 'alias' or a path inside a registered repository -> (alias, path in repo)."""
    spec = spec or "."
    alias, sep, inner = spec.partition(":")
    registered = repositories.get_repositories()
    if sep and alias in registered:
        return alias, clean(inner)
    if spec in registered:
        return spec, ""
    absolute = os.path.realpath(spec)
    found = repositories.resolve(absolute) if os.path.exists(absolute) else None
    if found:
        root = os.path.realpath(registered[found]["path"])
        return found, clean(os.path.relpath(absolute, root)) if absolute != root else ""
    from omg.core.exceptions import RepositoryDoesNotExistsException
    raise RepositoryDoesNotExistsException(f"'{spec}' is neither a repository (alias[:path]) nor inside one")


def complete_target(ctx, current: str) -> List[str]:
    """Completion of 'alias:path' (paths come from the tree: nothing is downloaded)."""
    registered = repositories.get_repositories()
    alias, sep, inner = current.partition(":")
    if not sep or alias not in registered:
        return [a + ":" for a in registered if a.startswith(current)] + [a for a in registered if a.startswith(current)]
    parent = posixpath.dirname(inner)
    try:
        entries = ctx.vfs.source(alias).list(parent)
    except Exception:
        return []
    return [f"{alias}:{e.path}{'/' if e.is_dir else ''}" for e in entries]
