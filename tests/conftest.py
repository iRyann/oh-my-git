import os
import subprocess

import pytest

import omg.core.config as config
import omg.core.repositories as repositories
import omg.core.tui.theme as theme
import omg.modules as modules

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Ada", "GIT_AUTHOR_EMAIL": "ada@example.com",
    "GIT_COMMITTER_NAME": "Ada", "GIT_COMMITTER_EMAIL": "ada@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
}


def git(*args, cwd=None, check=True):
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and result.returncode != 0:
        raise RuntimeError(result.stderr)
    return result.stdout.strip()


@pytest.fixture(autouse=True)
def omg_home(tmp_path, monkeypatch):
    """Every test gets its own OMG_HOME, plain output and fresh caches."""
    home = tmp_path / "omg-home"
    monkeypatch.setenv("OMG_HOME", str(home))
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("OMG_NERD_FONT", "0")
    monkeypatch.setenv("COLUMNS", "120")
    monkeypatch.delenv("OMG_THEME", raising=False)
    monkeypatch.delenv("OMG_DEBUG", raising=False)
    for key, value in GIT_ENV.items():
        monkeypatch.setenv(key, value)
    # ignore git settings injected through the environment (url rewrites, editors...)
    for key in list(os.environ):
        if key.startswith("GIT_CONFIG_") and key not in GIT_ENV:
            monkeypatch.delenv(key)
    config.reset()
    repositories.reset()
    theme.reset()
    modules.reset()
    yield home
    config.reset()
    repositories.reset()
    theme.reset()


@pytest.fixture
def make_repo(tmp_path):
    """make_repo("name", commits=1, origin=None) -> path of a fresh git repository."""
    def factory(name, commits=1, origin=None, files=None):
        path = tmp_path / "code" / name
        path.mkdir(parents=True)
        git("init", "-q", "-b", "main", cwd=path)
        for index in range(commits):
            for file_name, content in (files or {f"file{index}.txt": f"content {index}"}).items():
                (path / file_name).parent.mkdir(parents=True, exist_ok=True)
                (path / file_name).write_text(content)
            git("add", "-A", cwd=path)
            git("commit", "-q", "-m", f"commit {index}", cwd=path)
        if origin:
            git("remote", "add", "origin", origin, cwd=path)
        return str(path)
    return factory


@pytest.fixture
def remote_and_clone(tmp_path, make_repo):
    """A bare remote with one commit and a clone tracking it: (bare_path, clone_path)."""
    source = make_repo("source", commits=1)
    bare = tmp_path / "remote.git"
    git("clone", "-q", "--bare", source, str(bare))
    clone = tmp_path / "code" / "clone"
    git("clone", "-q", str(bare), str(clone))
    return str(bare), str(clone)


@pytest.fixture
def run_omg(capsys):
    """Run an omg command in-process: returns (exit_code, stdout, stderr)."""
    from omg.cli import main

    def runner(*argv):
        # every call behaves like a new process: nothing cached between commands
        config.reset()
        repositories.reset()
        theme.reset()
        modules.reset()
        code = 0
        try:
            main(list(argv))
        except SystemExit as exit_:
            code = exit_.code if isinstance(exit_.code, int) else (0 if exit_.code is None else 1)
        captured = capsys.readouterr()
        return code, captured.out, captured.err
    return runner
