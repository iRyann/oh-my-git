"""Phase 3: identity profiles."""
import json
import os
import subprocess
import sys

import pytest

from conftest import git
from omg.services.profiles import Profile, ProfileService, normalize_remote


def register(run_omg, *paths_):
    for path in paths_:
        code, _, err = run_omg("find", path, "-q")
        assert code == 0, err


@pytest.mark.parametrize("url,expected", [
    ("git@github.com:acme/api.git", "github.com/acme/api"),
    ("https://github.com/acme/api", "github.com/acme/api"),
    ("ssh://git@gitlab.com:22/group/sub/proj.git", "gitlab.com/group/sub/proj"),
    ("/local/path", ""),
])
def test_normalize_remote(url, expected):
    assert normalize_remote(url) == expected


def test_rules():
    work = Profile("work", match_remotes=["github.com/acme/**"], match_paths=["~/work/**"])
    assert work.matches_remote("git@github.com:acme/api.git")
    assert work.matches_remote("https://github.com/acme/deep/repo")
    assert not work.matches_remote("git@github.com:me/dotfiles.git")
    assert work.matches_path(os.path.expanduser("~/work/x"))
    assert not work.matches_path("/elsewhere")


def test_gitconfig_generation(omg_home):
    profile = Profile("work", user_name="Me", email="me@acme.com", ssh_key="~/.ssh/id_acme",
                      signing_key="ABCDEF", forges={"github.com": {"user": "me-acme", "token_env": "T"}})
    path = profile.write_gitconfig()
    get = lambda key: subprocess.run(["git", "config", "--file", path, "--get-all", key],
                                     capture_output=True, text=True).stdout.split("\n")[:-1]
    assert get("user.email") == ["me@acme.com"]
    assert "IdentitiesOnly=yes" in get("core.sshCommand")[0]
    assert get("gpg.format") == ["openpgp"] and get("commit.gpgsign") == ["true"]
    helpers = get("credential.https://github.com.helper")
    assert helpers[0] == "" and "omg credential --profile work" in helpers[1]
    assert any(o.startswith("core.sshCommand=") for o in profile.git_options())


def test_add_applies_to_matching_repositories(run_omg, make_repo):
    work_repo = make_repo("api", origin="git@github.com:acme/api.git")
    perso_repo = make_repo("dotfiles", origin="git@github.com:me/dotfiles.git")
    register(run_omg, work_repo, perso_repo)
    code, out, err = run_omg("profile", "add", "work", "--email", "me@acme.com", "--match", "github.com/acme/**")
    assert code == 0, err
    assert git("config", "user.email", cwd=work_repo) == "me@acme.com"
    assert git("config", "user.email", cwd=perso_repo, check=False) == ""
    code, out, _ = run_omg("--json", "list")
    data = json.loads(out)
    repos = data["repositories"] if isinstance(data, dict) and "repositories" in data else data
    assert "work" in json.dumps(repos)


def test_registration_assigns_profile_by_rule(run_omg, make_repo):
    run_omg("profile", "add", "work", "--email", "me@acme.com", "--match", "github.com/acme/**")
    path = make_repo("api", origin="git@github.com:acme/api.git")
    register(run_omg, path)
    assert git("config", "user.email", cwd=path) == "me@acme.com"


def test_apply_forced_then_doctor_detects_leak(run_omg, make_repo):
    path = make_repo("api", commits=2, origin="git@github.com:acme/api.git")
    register(run_omg, path)
    run_omg("profile", "add", "perso", "--email", "ada@example.com", "--no-apply")
    run_omg("profile", "add", "work", "--email", "me@acme.com", "--no-apply")
    code, out, err = run_omg("profile", "apply", "api", "--as", "work")
    assert code == 0, err
    code, out, _ = run_omg("--json", "profile", "doctor")
    findings = json.loads(out)["findings"]["api"]
    assert any("ada@example.com" in message and level == "warning" for level, message in findings)


def test_doctor_detects_not_applied(run_omg, make_repo):
    path = make_repo("api", origin="git@github.com:acme/api.git")
    register(run_omg, path)
    run_omg("profile", "add", "work", "--email", "me@acme.com", "--default", "--no-apply")
    code, out, _ = run_omg("profile", "doctor")
    assert code == 1 and "not applied" in out


def test_rm_detaches_repositories(run_omg, make_repo):
    path = make_repo("api", origin="git@github.com:acme/api.git")
    register(run_omg, path)
    run_omg("profile", "add", "work", "--email", "me@acme.com", "--match", "github.com/acme/**")
    code, _, err = run_omg("profile", "rm", "work")
    assert code == 0, err
    assert git("config", "user.email", cwd=path, check=False) == ""


def test_token_never_given_in_clear(run_omg):
    code, _, err = run_omg("profile", "add", "w", "--forge", "github.com=me@ghp_secret")
    assert code != 0


def test_credential_helper(omg_home, monkeypatch):
    service = ProfileService()
    service.put(Profile("work", forges={"github.com": {"user": "me-acme", "token_env": "ACME_TOKEN"}}))
    env = dict(os.environ, ACME_TOKEN="s3cret", PYTHONPATH=os.path.join(os.path.dirname(__file__), "..", "src"))
    result = subprocess.run([sys.executable, "-m", "omg", "credential", "--profile", "work", "get"],
                            input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True, env=env)
    assert result.stdout == "username=me-acme\npassword=s3cret\n"
    result = subprocess.run([sys.executable, "-m", "omg", "credential", "--profile", "work", "get"],
                            input="protocol=https\nhost=gitlab.com\n\n", capture_output=True, text=True, env=env)
    assert result.stdout == ""


def test_clone_uses_profile_options(run_omg, remote_and_clone, tmp_path, monkeypatch):
    bare, _ = remote_and_clone
    run_omg("profile", "add", "work", "--email", "me@acme.com", "--ssh-key", "/k", "--root", str(tmp_path / "work"))
    calls = []
    import omg.core.git as git_module
    real_call = git_module.call
    monkeypatch.setattr(git_module, "call", lambda args, path=None, *a, **k: calls.append(args) or real_call(args, path, *a, **k))
    code, out, err = run_omg("clone", bare, "--profile", "work")
    assert code == 0, err
    flat = " ".join(" ".join(c) for c in calls)
    assert "core.sshCommand=ssh -i /k" in flat
    clone = tmp_path / "work" / "remote"
    assert clone.exists() or any(p.name.startswith("remote") for p in (tmp_path / "work").rglob("*"))
