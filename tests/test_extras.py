"""Phase 6: stats, ui (Textual, optional), mount (operations only)."""
import asyncio
import datetime
import errno
import json
import os
from collections import Counter

import pytest

from conftest import git


def register(run_omg, *paths_):
    for path in paths_:
        code, _, err = run_omg("find", path, "-q")
        assert code == 0, err


# ------------------------------------------------------------------ stats
def test_streaks():
    from omg.commands.stats import streaks
    today = datetime.date(2026, 12, 9)
    days = Counter({today: 1, today - datetime.timedelta(1): 2, today - datetime.timedelta(5): 1,
                    today - datetime.timedelta(6): 1, today - datetime.timedelta(7): 1})
    assert streaks(days, today) == (2, 3)


def test_stats(run_omg, make_repo):
    register(run_omg, make_repo("a", commits=3), make_repo("b", commits=1))
    code, out, err = run_omg("--json", "stats", "-w", "4")
    assert code == 0, err
    data = json.loads(out)
    assert data["commits"] == 4 and data["active_days"] == 1 and data["current_streak"] == 1
    assert data["repositories"][0] == {"alias": "a", "commits": 3}
    code, out, _ = run_omg("stats", "-w", "8")
    assert "Mon" in out and "commits" in out and "■" in out


def test_stats_mine(run_omg, make_repo, monkeypatch):
    register(run_omg, make_repo("a", commits=2))
    run_omg("profile", "add", "me", "--email", "someone@else.com", "--no-apply")
    code, out, _ = run_omg("--json", "stats", "--mine")
    assert json.loads(out)["commits"] == 0


# ------------------------------------------------------------------ mount
@pytest.fixture
def fs(run_omg, make_repo):
    from omg.core.context import Context
    from omg.services.fusefs import RepositoryFS
    path = make_repo("app", files={"README.md": "hello\n", "src/main.py": "print(1)\n"})
    os.chmod(os.path.join(path, "src", "main.py"), 0o755)
    git("add", "-A", cwd=path)
    git("commit", "-q", "-m", "exec", cwd=path)
    register(run_omg, path, make_repo("other"))
    import omg.core.repositories as repositories
    repositories.reset()
    return RepositoryFS(Context(), ["app", "other"])


def test_fs_root_and_dirs(fs):
    assert set(fs.readdir("/")) >= {"app", "other"}
    assert "src" in fs.readdir("/app")
    assert fs.readdir("/app/src")[2:] == ["main.py"]
    import stat
    assert stat.S_ISDIR(fs.getattr("/app")["st_mode"])
    attrs = fs.getattr("/app/src/main.py")
    assert stat.S_ISREG(attrs["st_mode"]) and attrs["st_mode"] & 0o111 and attrs["st_size"] == 9


def test_fs_read(fs):
    assert fs.read("/app/README.md", 3, 1) == b"ell"
    with pytest.raises(OSError) as error:
        fs.getattr("/app/nope")
    assert error.value.errno == errno.ENOENT
    with pytest.raises(OSError) as error:
        fs.getattr("/unknown")
    assert error.value.errno == errno.ENOENT
    with pytest.raises(OSError) as error:
        fs.open("/app/README.md", os.O_WRONLY)
    assert error.value.errno == errno.EROFS


def test_fs_single(fs):
    from omg.services.fusefs import RepositoryFS
    single = RepositoryFS(fs.ctx, ["app"], single=True)
    assert "README.md" in single.readdir("/")
    assert single.read("/README.md", 100, 0) == b"hello\n"


def test_mount_without_fuse(run_omg, make_repo, tmp_path, monkeypatch):
    import builtins
    real_import = builtins.__import__

    def no_fuse(name, *args, **kwargs):
        if name in ("fuse", "mfusepy"):
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_fuse)
    register(run_omg, make_repo("app"))
    code, _, err = run_omg("mount", str(tmp_path / "mnt"))
    assert code != 0 and "omg[fuse]" in err


# ------------------------------------------------------------------ ui
def test_ui(run_omg, make_repo):
    pytest.importorskip("textual")
    from omg.core.context import Context
    from omg.ui.app import OmgApp
    import omg.core.repositories as repositories
    dirty = make_repo("dirty")
    open(os.path.join(dirty, "file0.txt"), "w").write("changed")
    register(run_omg, make_repo("alpha"), dirty)
    repositories.reset()

    async def scenario():
        app = OmgApp(Context())
        async with app.run_test(size=(120, 30)) as pilot:
            await app.workers.wait_for_complete()
            await pilot.pause()
            table = app.query_one("DataTable")
            assert table.row_count == 2
            details = str(app.query_one("#details").render())
            assert "alpha" in details
            await pilot.press("slash", "d", "i", "r")
            await pilot.pause()
            assert table.row_count == 1
            await pilot.press("escape")
            await pilot.pause()
            assert table.row_count == 2
            await pilot.press("down", "enter")
            await pilot.pause()
        return app.return_value

    assert asyncio.run(scenario()) == dirty
