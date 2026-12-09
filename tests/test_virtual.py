"""Phase 5: virtual repositories (partial clone backend, api backend, browse commands)."""
import json
import os

import pytest

from conftest import git
from omg.services import forges


@pytest.fixture
def upstream(tmp_path, make_repo):
    """A file:// remote allowing partial clones, with a small tree."""
    source = make_repo("upstream", files={
        "README.md": "# Upstream\nhello world\n",
        "src/main.py": "print('hello')\n# TODO: more\n",
        "src/util/helpers.py": "def helper():\n    return 42\n",
        "docs/guide.md": "guide\n",
        "logo.bin": "\0\1\2binary",
    })
    bare = tmp_path / "upstream.git"
    git("clone", "-q", "--bare", source, str(bare))
    git("config", "uploadpack.allowFilter", "true", cwd=bare)
    git("config", "uploadpack.allowAnySHA1InWant", "true", cwd=bare)
    return "file://" + str(bare)


@pytest.fixture
def virtual(run_omg, upstream):
    code, out, err = run_omg("clone", upstream, "--virtual", "-a", "up")
    assert code == 0, err + out
    return "up"


def test_virtual_clone_is_registered_and_small(run_omg, virtual, omg_home):
    code, out, _ = run_omg("--json", "list")
    assert '"kind": "virtual"' in out
    cache = os.path.join(str(omg_home), "cache")
    assert os.path.isdir(cache)
    assert not any(name == "main.py" for _, _, files in os.walk(cache) for name in files)


def test_ls_and_tree(run_omg, virtual):
    code, out, err = run_omg("ls", "up")
    assert code == 0, err
    assert "src/" in out and "README.md" in out
    code, out, _ = run_omg("ls", "up:src")
    assert "main.py" in out and "util/" in out
    code, out, _ = run_omg("--json", "ls", "up:src/util")
    assert json.loads(out)["entries"][0]["name"] == "helpers.py"
    code, out, _ = run_omg("tree", "up", "-L", "3")
    assert "helpers.py" in out and "└──" in out
    code, _, err = run_omg("ls", "up:nope")
    assert code != 0 and "does not exist" in err


def test_cat_downloads_one_file(run_omg, virtual):
    code, out, err = run_omg("cat", "up:src/main.py")
    assert code == 0, err
    assert out == "print('hello')\n# TODO: more\n"
    code, out, err = run_omg("cat", "up:logo.bin")
    assert "binary" in err
    code, _, err = run_omg("cat", "up:src")
    assert code != 0 and "directory" in err


def test_cat_works_on_regular_repositories(run_omg, make_repo):
    path = make_repo("real", files={"a.txt": "committed\n"})
    run_omg("find", path, "-q")
    open(os.path.join(path, "a.txt"), "w").write("changed but not committed")
    code, out, _ = run_omg("cat", "real:a.txt")
    assert out == "committed\n"


def test_shell_commands(run_omg, virtual):
    code, out, err = run_omg("shell", "up", "-c", "cd src", "-c", "pwd", "-c", "ls", "-c", "find *.py",
                             "-c", "grep TODO", "-c", "cd ..", "-c", "cat README.md", "-c", "cd nope")
    assert code == 0, err
    assert "/src" in out
    assert "main.py" in out and "util/helpers.py" in out
    assert "main.py:2:" in out
    assert "hello world" in out
    assert "not a directory" in out


def test_shell_completion(virtual):
    from omg.commands.shell import RepositoryShell
    from omg.core.context import Context
    ctx = Context()
    shell = RepositoryShell(ctx, "up", ctx.vfs.source("up"))
    assert shell.complete_cd("s", "cd s", 3, 4) == ["src/"]
    assert shell.complete_cat("ma", "cat src/ma", 8, 10) == ["main.py"]


def test_target_completion(virtual):
    from omg.core.completion import complete
    assert "up:" in complete(["omg", "cat", "u"], 2)
    assert "up:src/" in complete(["omg", "cat", "up:"], 2)
    assert "up:src/main.py" in complete(["omg", "ls", "up:src/m"], 2)


def test_fetch_refreshes_virtual(run_omg, virtual, upstream, tmp_path):
    work = tmp_path / "pusher"
    git("clone", "-q", upstream, str(work))
    (work / "NEW.md").write_text("new")
    git("add", "-A", cwd=work)
    git("commit", "-q", "-m", "new", cwd=work)
    git("push", "-q", cwd=work)
    code, out, err = run_omg("fetch", "up")
    assert code == 0, err
    code, out, _ = run_omg("ls", "up")
    assert "NEW.md" in out


def test_materialize_sparse(run_omg, virtual, tmp_path, omg_home):
    destination = tmp_path / "materialized"
    code, out, err = run_omg("materialize", "up", "--sparse", "src", "-p", str(destination))
    assert code == 0, err + out
    assert (destination / "src" / "main.py").exists()
    assert not (destination / "docs").exists()
    code, out, _ = run_omg("--json", "list")
    assert '"kind": "virtual"' not in out and '"kind": "local"' in out
    other = os.path.join(str(omg_home), "cache", "other")
    assert not os.path.isdir(other) or not os.listdir(other)


def test_api_backend(run_omg, virtual, monkeypatch, omg_home):
    asked = []

    class FakeForge:
        def tree(self, path, ref):
            return [{"path": "src", "type": "tree", "sha": "t1"},
                    {"path": "src/app.py", "type": "blob", "sha": "abc123"}]

        def blob(self, path, sha):
            asked.append(sha)
            return b"from api\n"

    from omg.services.forges import ForgeService
    monkeypatch.setattr(ForgeService, "forge_for", lambda self, host, alias=None: FakeForge())
    code, out, err = run_omg("ls", "up:src", "--backend", "api")
    assert code == 0, err
    assert "app.py" in out
    for _ in range(2):
        code, out, _ = run_omg("cat", "up:src/app.py", "--backend", "api")
        assert out == "from api\n"
    assert asked == ["abc123"]  # second read comes from the blob cache
