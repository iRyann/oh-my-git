"""Phase 4: forges, remote listing, export/bootstrap, update."""
import json
import os

import pytest

from conftest import git
from omg.services import forges
from omg.services.forges import ForgeService
from omg.services.profiles import ProfileService


def register(run_omg, *paths_):
    for path in paths_:
        code, _, err = run_omg("find", path, "-q")
        assert code == 0, err


@pytest.fixture
def fake_http(monkeypatch):
    """routes: {url substring: json payload}; records the urls asked."""
    routes, asked = {}, []

    def get_json(self, url):
        asked.append((url, self.token))
        for key, payload in routes.items():
            if key in url:
                return payload, {}
        raise forges.ForgeError(f"not found: {url}")

    monkeypatch.setattr(forges.Http, "get_json", get_json)
    monkeypatch.setattr(forges.Http, "get_bytes", lambda self, url, accept=None: routes[url])
    return routes, asked


@pytest.mark.parametrize("spec,protocol,url", [
    ("gh:acme/api", "ssh", "git@github.com:acme/api.git"),
    ("gl:group/sub/proj", "https", "https://gitlab.com/group/sub/proj.git"),
    ("acme/api", "ssh", "git@github.com:acme/api.git"),
    ("https://example.com/x/y.git", "ssh", "https://example.com/x/y.git"),
])
def test_expand(spec, protocol, url):
    assert ForgeService(ProfileService()).expand(spec, protocol=protocol).url == url


def test_parse():
    ref = ForgeService.parse("git@gitlab.com:group/sub/proj.git")
    assert (ref.host, ref.owner, ref.name) == ("gitlab.com", "group/sub", "proj")


def test_token_comes_from_profile(fake_http, monkeypatch, run_omg):
    routes, asked = fake_http
    monkeypatch.setenv("ACME", "tok")
    run_omg("profile", "add", "work", "--forge", "github.com=me@env:ACME", "--no-apply")
    routes["/repos/acme/api/pulls"] = []
    routes["/repos/acme/api"] = {"description": "API", "stargazers_count": 3, "open_issues_count": 1}
    summary = ForgeService(ProfileService()).repository_summary("git@github.com:acme/api.git")
    assert summary["stars"] == 3 and summary["description"] == "API"
    assert all(token == "tok" for _, token in asked)


def test_summary_is_none_when_unreachable(fake_http):
    assert ForgeService(ProfileService()).repository_summary("git@github.com:x/y.git") is None


def test_remote_ls_marks_cloned(fake_http, run_omg, make_repo):
    routes, _ = fake_http
    register(run_omg, make_repo("api", origin="git@github.com:acme/api.git"))
    routes["/orgs/acme/repos"] = [
        {"name": "api", "full_name": "acme/api", "archived": False, "fork": False, "stargazers_count": 2},
        {"name": "web", "full_name": "acme/web", "archived": False, "fork": False},
        {"name": "old", "full_name": "acme/old", "archived": True, "fork": False},
    ]
    code, out, err = run_omg("--json", "remote", "ls", "gh:acme")
    assert code == 0, err
    repos = {r["name"]: r for r in json.loads(out)["repositories"]}
    assert set(repos) == {"api", "web"}
    assert repos["api"]["alias"] == "api" and repos["web"]["alias"] is None
    code, out, _ = run_omg("remote", "ls", "gh:acme", "--all")
    assert "old" in out and "archived" in out


def test_info_shows_forge(fake_http, run_omg, make_repo):
    routes, _ = fake_http
    path = make_repo("api", origin="git@github.com:acme/api.git")
    register(run_omg, path)
    routes["/repos/acme/api/pulls"] = [{}]
    routes["/repos/acme/api/releases/latest"] = {"tag_name": "v9.0.0"}
    routes["/repos/acme/api"] = {"description": "The API", "stargazers_count": 42, "open_issues_count": 5}
    code, out, err = run_omg("info", "api")
    assert code == 0, err
    assert "v9.0.0" in out and "42" in out and "omg update api" in out


def test_export_then_bootstrap(run_omg, remote_and_clone, tmp_path, omg_home):
    bare, clone = remote_and_clone
    register(run_omg, clone)
    run_omg("tag", "clone", "-a", "work")
    run_omg("profile", "add", "work", "--email", "me@acme.com", "--no-apply")
    run_omg("profile", "apply", "clone", "--as", "work")
    manifest_path = tmp_path / "m.json"
    code, out, err = run_omg("export", "-o", str(manifest_path))
    assert code == 0, err
    data = json.loads(manifest_path.read_text())
    assert data["repositories"][0]["origin"] == bare
    assert data["repositories"][0]["profile"] == "work"
    assert "work" in data["profiles"]

    # a brand new machine
    import shutil
    shutil.rmtree(omg_home)
    destination = tmp_path / "new-machine" / "clone"
    data["repositories"][0]["path"] = str(destination)
    manifest_path.write_text(json.dumps(data))
    code, out, _ = run_omg("bootstrap", str(manifest_path), "--dry-run")
    assert "clone" in out and not destination.exists()
    code, out, err = run_omg("bootstrap", str(manifest_path), "-y")
    assert code == 0, err + out
    assert (destination / ".git").exists()
    assert git("config", "user.email", cwd=destination) == "me@acme.com"
    code, out, _ = run_omg("bootstrap", str(manifest_path), "-y")
    assert "1 already there" in out + _


def test_update_checks_out_latest_tag(run_omg, remote_and_clone, tmp_path):
    bare, clone = remote_and_clone
    register(run_omg, clone)
    other = tmp_path / "publisher"
    git("clone", "-q", bare, str(other))
    for version in ("v1.2.0", "v1.10.0", "v2.0.0-rc1"):
        (other / "VERSION").write_text(version)
        git("add", "-A", cwd=other)
        git("commit", "-q", "-m", version, cwd=other)
        git("tag", version, cwd=other)
    git("push", "-q", "--tags", cwd=other)
    code, out, err = run_omg("--json", "update", "clone")
    assert code == 0, err
    assert json.loads(out)["target"] == "v1.10.0"
    assert open(os.path.join(clone, "VERSION")).read() == "v1.10.0"
    open(os.path.join(clone, "VERSION"), "w").write("local")
    code, _, err = run_omg("update", "clone", "--pre")
    assert code != 0 and "local changes" in err
