import json
import os
import subprocess

import pytest

import omg.core.repositories as repositories
from conftest import git


def register(run_omg, *paths_):
    for path in paths_:
        code, _, err = run_omg("find", path, "-q")
        assert code == 0, err


# --------------------------------------------------------------------------- #
# general
# --------------------------------------------------------------------------- #
def test_dashboard_lists_the_commands(run_omg):
    code, out, _ = run_omg()
    assert code == 0
    assert "omg list" in out and "omg info" in out and "omg config" in out


def test_unknown_command(run_omg):
    code, _, err = run_omg("nope")
    assert code == 1
    assert "'nope' is not an omg command" in err


def test_version(run_omg):
    code, out, _ = run_omg("--version")
    assert code == 0 and out.startswith("omg ")


def test_debug_shows_tracebacks(run_omg, monkeypatch):
    from omg.commands.list import ListCommand

    def boom(self, ctx, args):
        raise ValueError("kaboom")
    monkeypatch.setattr(ListCommand, "run", boom)

    code, _, err = run_omg("list")
    assert code == 1 and "kaboom" in err and "--debug" in err and "Traceback" not in err

    code, _, err = run_omg("--debug", "list")
    assert code == 1 and "Traceback" in err and "ValueError: kaboom" in err


def test_custom_plugins_are_loaded_from_omg_home(run_omg, omg_home):
    plugins = omg_home / "plugins"
    plugins.mkdir(parents=True)
    (plugins / "hello.py").write_text("DESCRIPTION = 'say hi'\ndef entrypoint(argv):\n    print('hi', *argv)\n")
    # a plugin named like a stdlib module must neither break nor shadow anything
    (plugins / "json.py").write_text("def entrypoint(argv):\n    print('json plugin')\n")

    assert run_omg("hello", "there")[1] == "hi there\n"
    assert run_omg("json")[1] == "json plugin\n"
    assert json.dumps({"ok": 1}) == '{"ok": 1}'
    assert "say hi" in run_omg()[1]


def test_autocomplete(run_omg, make_repo):
    register(run_omg, make_repo("api"))
    assert "list" in run_omg("autocomplete", "1", "omg")[1].split()
    assert run_omg("autocomplete", "2", "omg", "info")[1].split() == ["api"]
    assert run_omg("autocomplete", "3", "omg", "config", "theme")[1].split() == ["mocha", "macchiato", "frappe", "latte"]


# --------------------------------------------------------------------------- #
# register management
# --------------------------------------------------------------------------- #
def test_find_list_and_info(run_omg, make_repo):
    api = make_repo("api", files={"main.py": "print()", "README.md": "# api\n\nThe API.\n"})
    make_repo("web")
    code, out, _ = run_omg("find", os.path.dirname(api))
    assert code == 0 and "2 repositories, 2 new" in out

    code, out, _ = run_omg("list")
    assert code == 0
    assert "api" in out and "web" in out and "2 clean" in out

    code, out, _ = run_omg("info", "api")
    assert code == 0
    assert "The API." in out and "Python" in out and "commit 0" in out


def test_find_does_not_register_twice(run_omg, make_repo):
    path = make_repo("api")
    register(run_omg, path)
    _, out, _ = run_omg("find", path)
    assert "0 new" in out
    assert list(repositories.get_repositories()) == ["api"]


def test_list_dirty_filter(run_omg, make_repo):
    clean, dirty = make_repo("clean"), make_repo("dirty")
    open(os.path.join(dirty, "x"), "w").write("x")
    register(run_omg, clean, dirty)
    _, out, _ = run_omg("list", "--dirty")
    assert "dirty" in out and "clean " not in out


def test_tag_and_icon(run_omg, make_repo):
    register(run_omg, make_repo("api"))
    assert run_omg("tag", "api", "--add", "work", "backend")[0] == 0
    assert run_omg("icon", "api", "--add", "👩‍💻")[0] == 0
    assert run_omg("icon", "api", "--add", "🇫🇷")[0] == 0
    code, _, err = run_omg("icon", "api", "--add", "ab")
    assert code == 1 and "not a valid icon" in err
    repository = repositories.get_repository("api")
    assert repository["tags"] == ["work", "backend"]
    assert repository["icons"] == ["👩‍💻", "🇫🇷"]


def test_rename_alias_and_directory(run_omg, make_repo):
    path = make_repo("api")
    register(run_omg, path)
    assert run_omg("rename", "api", "service", "--full")[0] == 0
    new_path = os.path.join(os.path.dirname(path), "service")
    assert os.path.isdir(new_path) and not os.path.exists(path)
    assert repositories.get_repository("service")["path"] == new_path
    code, _, err = run_omg("rename", "service", "../escape", "-d")
    assert code == 1 and "not a valid directory name" in err


def test_rm_requires_a_selection(run_omg, make_repo):
    register(run_omg, make_repo("api"))
    code, _, err = run_omg("rm")
    assert code == 2 and "select repositories" in err
    assert "api" in repositories.get_repositories()


def test_rm_missing(run_omg, make_repo, tmp_path):
    keep, gone = make_repo("keep"), make_repo("gone")
    register(run_omg, keep, gone)
    subprocess.run(["rm", "-rf", gone], check=True)
    code, out, _ = run_omg("rm", "--missing")
    assert code == 0
    assert list(repositories.get_repositories()) == ["keep"]


def test_rm_hard_asks_for_confirmation(run_omg, make_repo, monkeypatch):
    path = make_repo("api")
    register(run_omg, path)
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    assert run_omg("rm", "api", "--hard")[0] == 0
    assert os.path.isdir(path)
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    assert run_omg("rm", "api", "--hard")[0] == 0
    assert not os.path.exists(path) and repositories.get_repositories() == {}


# --------------------------------------------------------------------------- #
# git operations
# --------------------------------------------------------------------------- #
def test_clone_derives_the_name_without_mangling_it(run_omg, make_repo, tmp_path, monkeypatch):
    from omg.commands.clone import repository_name_from_url
    assert repository_name_from_url("git@github.com:me/my.github.io.git") == "my.github.io"
    assert repository_name_from_url("https://github.com/me/api/") == "api"

    source = make_repo("site.github.io")
    bare = tmp_path / "my.github.io.git"
    git("clone", "-q", "--bare", source, str(bare))
    monkeypatch.chdir(tmp_path)
    code, out, err = run_omg("clone", str(bare), "-t", "web")
    assert code == 0, err
    repository = repositories.get_repository("my.github.io")
    assert repository["path"] == str(tmp_path / "my.github.io")
    assert repository["tags"] == ["web"] and repository["author"] == "Ada"


def test_commit_keeps_quotes_and_does_not_use_a_shell(run_omg, make_repo, tmp_path):
    path = make_repo("api")
    register(run_omg, path)
    open(os.path.join(path, "x"), "w").write("x")
    git("add", "x", cwd=path)
    message = 'fix "quoted" $(touch pwned) `id`'
    code, _, _ = run_omg("commit", "api", "-q", "-m", message)
    assert code == 0
    assert git("log", "-1", "--format=%s", cwd=path) == message
    assert not os.path.exists(os.path.join(path, "pwned"))


def test_legacy(run_omg, make_repo):
    path = make_repo("api")
    register(run_omg, path)
    assert run_omg("legacy", "-a", "api", "tag -a v1.0 -m 'first release'")[0] == 0
    assert git("tag", "-n1", cwd=path).split() == ["v1.0", "first", "release"]
    assert run_omg("legacy", "-a", "api", "checkout does-not-exist")[0] != 0


def test_pull_reports_each_repository(run_omg, remote_and_clone, make_repo, tmp_path):
    bare, clone = remote_and_clone
    lonely = make_repo("lonely")
    register(run_omg, clone, lonely)
    other = tmp_path / "other"
    git("clone", "-q", bare, str(other))
    (other / "new.txt").write_text("n")
    git("add", "-A", cwd=other)
    git("commit", "-qm", "new", cwd=other)
    git("push", "-q", cwd=other)

    code, out, _ = run_omg("pull")

    assert code == 0
    assert "1 new commit" in out and "no upstream" in out
    assert "1 updated" in out and "1 skipped" in out
    assert os.path.exists(os.path.join(clone, "new.txt"))


def test_pull_selects_by_tag(run_omg, remote_and_clone, make_repo):
    _, clone = remote_and_clone
    register(run_omg, clone, make_repo("other"))
    run_omg("tag", "clone", "--add", "work")
    _, out, _ = run_omg("pull", "-t", "work")
    assert "1 repository" in out and "other" not in out


def test_origin_never_goes_through_a_shell(run_omg, make_repo, monkeypatch):
    origin = "git@github.com:me/x';touch pwned;'.git"
    register(run_omg, make_repo("api", origin=origin))
    run_omg("config", "prefered-web_browser", "firefox --new-tab")
    calls = []
    monkeypatch.setattr("subprocess.Popen", lambda args, **kwargs: calls.append(args))

    assert run_omg("origin", "api", "--show")[1].strip() == origin
    assert run_omg("origin", "api")[0] == 0
    assert calls == [["firefox", "--new-tab", "https://github.com/me/x';touch pwned;'"]]


# --------------------------------------------------------------------------- #
# run: scripts need an approval
# --------------------------------------------------------------------------- #
@pytest.fixture
def repo_with_script(run_omg, make_repo):
    path = make_repo("api")
    os.makedirs(os.path.join(path, ".omg"))
    with open(os.path.join(path, ".omg", "scripts.json"), "w") as file:
        json.dump({"hello": "touch ran"}, file)
    register(run_omg, path)
    return path


def test_run_refused_script_is_not_executed(run_omg, repo_with_script, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    code, out, err = run_omg("run", "api", "hello")
    assert code == 1 and "touch ran" in out
    assert not os.path.exists(os.path.join(repo_with_script, "ran"))


def test_run_approval_is_remembered_until_the_script_changes(run_omg, repo_with_script, monkeypatch):
    answers = iter(["y"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert run_omg("run", "api", "hello")[0] == 0
    assert os.path.exists(os.path.join(repo_with_script, "ran"))

    os.remove(os.path.join(repo_with_script, "ran"))
    assert run_omg("run", "api", "hello")[0] == 0  # no question asked: `answers` is exhausted
    assert os.path.exists(os.path.join(repo_with_script, "ran"))

    with open(os.path.join(repo_with_script, ".omg", "scripts.json"), "w") as file:
        json.dump({"hello": "touch changed"}, file)
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    assert run_omg("run", "api", "hello")[0] == 1
    assert not os.path.exists(os.path.join(repo_with_script, "changed"))


def test_run_lists_scripts(run_omg, repo_with_script):
    code, out, _ = run_omg("run", "api")
    assert code == 0 and "hello" in out and "touch ran" in out


# --------------------------------------------------------------------------- #
# config
# --------------------------------------------------------------------------- #
def test_config(run_omg, omg_home):
    assert run_omg("config", "theme", "latte")[0] == 0
    assert run_omg("config", "theme")[1].strip() == "latte"
    assert run_omg("config", "theme", "neon")[0] == 1
    assert run_omg("config", "nerd-font", "false")[0] == 0
    assert json.loads((omg_home / "config.json").read_text()) == {"theme": "latte", "nerd-font": False}


def test_corrupted_register_is_reported_not_wiped(run_omg, omg_home):
    omg_home.mkdir()
    (omg_home / "repositories.json").write_text("{oops")
    code, _, err = run_omg("list")
    assert code == 1 and "not valid JSON" in err
    assert any(name.startswith("repositories.json.corrupted-") for name in os.listdir(omg_home))
