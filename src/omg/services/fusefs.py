"""Read-only filesystem view of repositories, for `omg mount` (FUSE).

This class has no dependency on FUSE itself, so it can be tested anywhere; `omg mount`
plugs it into fusepy (`pip install 'omg[fuse]'`). Layout of the mount point:

    <mount>/<alias>/<path in the repository>      (every repository)
    <mount>/<path in the repository>              (with a single repository)

Contents come from the committed tree (virtual repositories download a file the first
time it is read, like `omg cat`).
"""
import errno
import os
import stat
import threading
import time
from typing import Dict, List

from omg.services.vfs import clean


class RepositoryFS:
    def __init__(self, ctx, aliases: List[str], single: bool = False, backend: str = None):
        self.ctx = ctx
        self.aliases = list(aliases)
        self.single = single and len(self.aliases) == 1
        self.backend = backend
        self.sources: Dict[str, object] = {}
        self.blobs: Dict[str, bytes] = {}
        self.lock = threading.Lock()
        self.mounted_at = time.time()

    # ------------------------------------------------------------------ helpers
    def source(self, alias):
        with self.lock:
            if alias not in self.sources:
                self.sources[alias] = self.ctx.vfs.source(alias, self.backend)
            return self.sources[alias]

    def split(self, path: str):
        parts = clean(path).split("/", 1) if clean(path) else []
        if self.single:
            return self.aliases[0], clean(path)
        if not parts:
            return None, ""
        alias = parts[0]
        if alias not in self.aliases:
            raise OSError(errno.ENOENT, "no such repository", path)
        return alias, parts[1] if len(parts) > 1 else ""

    def _directory(self):
        return {"st_mode": stat.S_IFDIR | 0o555, "st_nlink": 2, "st_size": 0,
                "st_mtime": self.mounted_at, "st_ctime": self.mounted_at, "st_atime": self.mounted_at}

    def _data(self, alias, path, entry) -> bytes:
        key = entry.sha
        if key not in self.blobs:
            self.blobs[key] = self.source(alias).read(path)
        return self.blobs[key]

    # ------------------------------------------------------------------ fuse operations
    def getattr(self, path, fh=None):
        alias, inner = self.split(path)
        if alias is None or not inner:
            return self._directory()
        entry = self.source(alias).entry(inner)
        if entry is None:
            raise OSError(errno.ENOENT, "no such file", path)
        if entry.is_dir or entry.type == "commit":
            return self._directory()
        attrs = self._directory()
        mode = 0o555 if entry.mode == "100755" else 0o444
        kind = stat.S_IFLNK if entry.mode == "120000" else stat.S_IFREG
        size = len(self.blobs[entry.sha]) if entry.sha in self.blobs else getattr(entry, "size", 0)
        if not size:
            size = self.size_of(alias, entry)
        attrs.update(st_mode=kind | mode, st_nlink=1, st_size=size)
        return attrs

    def size_of(self, alias, entry) -> int:
        """Object size without downloading it when git knows it (cat-file -s), else read it."""
        repository = self.ctx.repos.get_repository(alias)
        code, out, _ = self.ctx.git.run(["cat-file", "-s", entry.sha], repository["path"])
        if code == 0 and out.strip().isdigit():
            return int(out.strip())
        return len(self._data(alias, entry.path, entry))

    def readdir(self, path, fh=None):
        alias, inner = self.split(path)
        if alias is None:
            return [".", ".."] + self.aliases
        entry = self.source(alias).entry(inner)
        if entry is None or not entry.is_dir:
            raise OSError(errno.ENOTDIR, "not a directory", path)
        return [".", ".."] + [e.name for e in self.source(alias).list(inner)]

    def open(self, path, flags):
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC):
            raise OSError(errno.EROFS, "read-only file system", path)
        return 0

    def read(self, path, size, offset, fh=None):
        alias, inner = self.split(path)
        entry = self.source(alias).entry(inner) if alias else None
        if entry is None or entry.is_dir:
            raise OSError(errno.EISDIR if entry else errno.ENOENT, "not a file", path)
        return self._data(alias, inner, entry)[offset:offset + size]

    def readlink(self, path):
        alias, inner = self.split(path)
        entry = self.source(alias).entry(inner)
        return self._data(alias, inner, entry).decode()

    def statfs(self, path):
        return {"f_bsize": 4096, "f_frsize": 4096, "f_blocks": 0, "f_bfree": 0, "f_bavail": 0, "f_namemax": 255}
