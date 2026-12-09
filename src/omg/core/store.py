"""Safe JSON persistence.

- atomic writes: data is written to a temporary file in the same directory, fsync'ed,
  then moved over the target with os.replace (a crash never leaves a half written file)
- an advisory lock (<file>.lock) serializes concurrent writers
- a corrupted file is never silently overwritten: it is kept aside as
  <file>.corrupted-<timestamp> and an error is raised
"""
import contextlib
import json
import os
import tempfile
import time
from typing import Any, Iterator

from omg.core.exceptions import CorruptedDataException

try:  # POSIX
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None
    try:
        import msvcrt
    except ImportError:
        msvcrt = None


@contextlib.contextmanager
def file_lock(path: str, timeout: float = 10.0) -> Iterator[None]:
    """Exclusive advisory lock on `path + '.lock'`."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    handle = open(path + ".lock", "a+")
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                if fcntl is not None:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                elif msvcrt is not None:  # pragma: no cover
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise CorruptedDataException(f"Could not lock {path}: another omg process is busy")
                time.sleep(0.05)
        yield
    finally:
        try:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            elif msvcrt is not None:  # pragma: no cover
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        finally:
            handle.close()


def read_json(path: str, default: Any) -> Any:
    """Read a JSON file. Missing or empty file -> `default`. Invalid JSON -> backup + error."""
    try:
        with open(path, "r", encoding="utf-8") as file:
            raw = file.read()
    except FileNotFoundError:
        return default
    if not raw.strip():
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError as error:
        backup = f"{path}.corrupted-{time.strftime('%Y%m%d-%H%M%S')}"
        os.replace(path, backup)
        raise CorruptedDataException(
            f"{path} was not valid JSON ({error.msg}, line {error.lineno}). "
            f"It has been moved to {backup}: fix it and move it back, or start from scratch.")


def write_json(path: str, data: Any, **dump_kwargs) -> None:
    """Atomically replace `path` with the JSON serialization of `data`."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    dump_kwargs.setdefault("indent", 2)
    dump_kwargs.setdefault("ensure_ascii", False)
    with file_lock(path):
        fd, tmp_path = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(data, file, **dump_kwargs)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(tmp_path, path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.remove(tmp_path)
            raise
