import os

import pytest

import omg.core.git as git
from conftest import git as run_git


@pytest.mark.parametrize("origin, expected", [
    ("git@github.com:iRyann/oh-my-git.git", "https://github.com/iRyann/oh-my-git"),
    ("ssh://git@gitlab.com/group/sub/repo.git", "https://gitlab.com/group/sub/repo"),
    ("https://github.com/a/b.git", "https://github.com/a/b"),
    ("https://example.com/a/b", "https://example.com/a/b"),
    ("/srv/git/repo.git", "/srv/git/repo.git"),
])
def test_web_url(origin, expected):
    assert git.web_url(origin) == expected


def test_status_of_a_clean_repository(make_repo):
    status = git.get_status(make_repo("clean"))
    assert status.state == "clean"
    assert status.branch == "main"
    assert status.last_commit.subject == "commit 0"
    assert not status.upstream


def test_status_counts_changes(make_repo):
    path = make_repo("dirty", files={"a.txt": "a", "b.txt": "b", "c.txt": "c"})
    open(os.path.join(path, "a.txt"), "w").write("changed")
    os.remove(os.path.join(path, "b.txt"))
    open(os.path.join(path, "new.txt"), "w").write("new")
    open(os.path.join(path, "staged.txt"), "w").write("s")
    run_git("add", "staged.txt", cwd=path)

    status = git.get_status(path)

    assert (status.staged, status.modified, status.deleted, status.untracked) == (1, 1, 1, 1)
    assert status.state == "dirty"


def test_status_ahead_and_behind(remote_and_clone, tmp_path):
    bare, clone = remote_and_clone
    other = tmp_path / "other"
    run_git("clone", "-q", bare, str(other))
    (other / "remote.txt").write_text("r")
    run_git("add", "-A", cwd=other)
    run_git("commit", "-qm", "remote work", cwd=other)
    run_git("push", "-q", cwd=other)
    (tmp_path / "code" / "clone" / "local.txt").write_text("l")
    run_git("add", "-A", cwd=clone)
    run_git("commit", "-qm", "local work", cwd=clone)
    run_git("fetch", "-q", cwd=clone)

    status = git.get_status(clone)

    assert (status.ahead, status.behind) == (1, 1)
    assert status.state == "diverged"
    assert status.upstream == "origin/main"


def test_status_of_missing_and_non_git_directories(tmp_path):
    assert git.get_status(str(tmp_path / "nope")).state == "missing"
    assert git.get_status(str(tmp_path)).state == "error"


def test_author_and_origin_of_an_empty_repository(make_repo):
    path = make_repo("empty", commits=0)
    assert git.get_origin(path) == ""
    run_git("config", "user.name", "Fallback", cwd=path)
    assert git.get_author(path) == "Fallback"


def test_languages_and_readme(make_repo):
    path = make_repo("lang", files={"a.py": "", "b.py": "", "c.js": "", "README.md": "# T\n\n![b](x)\n\nA **tiny** [demo](u).\n"})
    assert git.get_languages(path) == [("Python", pytest.approx(2 / 3)), ("JavaScript", pytest.approx(1 / 3))]
    assert git.get_readme_summary(path) == ("README.md", "A tiny demo.")


def test_exec_does_not_go_through_a_shell(make_repo, tmp_path):
    path = make_repo("safe")
    marker = tmp_path / "pwned"
    code, out = git.exec(f"log --format=%s; touch {marker}", path, capture=True)
    assert code is not None  # git refuses the weird argument instead of a shell running `touch`
    assert not marker.exists()
