"""Phase 2: everyday commands (fetch, status, exec, unpushed, pull, cd, run, init, doctor)."""
import json
import os
import subprocess

from conftest import git


def register(run_omg, *paths_):
    for path in paths_:
        code, _, err = run_omg("find", path, "-q")
        assert code == 0, err


def push_new_commit(tmp_path, bare, name="upstream.txt"):
    other = tmp_path / f"other-{name}"
    git("clone", "-q", bare, str(other))
    (other / name).write_text("new")
    git("add", "-A", cwd=other)
    git("commit", "-q", "-m", f"add {name}", cwd=other)
    git("push", "-q", cwd=other)


def test_fetch_and_status_show_behind(run_omg, remote_and_clone, tmp_path):
    bare, clone = remote_and_clone
    register(run_omg, clone)
    push_new_commit(tmp_path, bare)
    code, out, err = run_omg("--json", "fetch")
    assert code == 0, err
    outcomes = json.loads(out)
    assert outcomes[0]["alias"] == "clone"
    code, out, _ = run_omg("--json", "status", "--no-fetch")
    data = {entry["alias"]: entry["status"] for entry in json.loads(out)}
    assert data["clone"]["behind"] == 1 and data["clone"]["state"] == "behind"


def test_parallel_pull_fast_forwards(run_omg, remote_and_clone, tmp_path):
    bare, clone = remote_and_clone
    register(run_omg, clone)
    push_new_commit(tmp_path, bare)
    code, out, err = run_omg("pull")
    assert code == 0, err + out
    assert os.path.exists(os.path.join(clone, "upstream.txt"))


def test_pull_skips_repositories_without_upstream(run_omg, make_repo):
    register(run_omg, make_repo("lonely"))
    code, out, err = run_omg("pull")
    assert code == 0, err + out


def test_exec_runs_everywhere(run_omg, make_repo):
    register(run_omg, make_repo("a"), make_repo("b"))
    code, out, err = run_omg("--json", "exec", "--", "git", "rev-parse", "--abbrev-ref", "HEAD")
    assert code == 0, err
    outcomes = {o["alias"]: o for o in json.loads(out)}
    assert set(outcomes) == {"a", "b"}
    assert all("main" in o["output"] for o in outcomes.values())


def test_exec_reports_failures(run_omg, make_repo):
    register(run_omg, make_repo("a"))
    code, out, err = run_omg("exec", "-s", "--", "exit 3")
    assert code != 0


def test_unpushed_lists_local_work(run_omg, remote_and_clone, make_repo):
    _, clone = remote_and_clone
    register(run_omg, clone, make_repo("solo"))
    (open(os.path.join(clone, "wip.txt"), "w")).write("x")
    git("add", "-A", cwd=clone)
    git("commit", "-q", "-m", "local work", cwd=clone)
    code, out, err = run_omg("--json", "unpushed")
    assert code == 0, err
    aliases = {r["alias"] for r in json.loads(out)}
    assert "clone" in aliases


def test_cd_print_writes_only_the_path(run_omg, make_repo):
    path = make_repo("app")
    os.makedirs(os.path.join(path, "src"))
    register(run_omg, path)
    code, out, err = run_omg("cd", "app", "--print")
    assert code == 0, err
    assert out.strip() == path
    code, out, _ = run_omg("cd", "app/src", "--print")
    assert out.strip() == os.path.join(path, "src")


def test_cd_shell_integration_env(run_omg, make_repo, monkeypatch):
    register(run_omg, make_repo("app"))
    monkeypatch.setenv("OMG_SHELL_INTEGRATION", "1")
    code, out, _ = run_omg("cd", "app")
    assert code == 0 and out.strip().endswith("app")


def test_picker_fuzzy_filter():
    from omg.core.tui.picker import filter_items, fuzzy_score
    assert fuzzy_score("oml", "oh-my-lib") > 0
    assert fuzzy_score("zz", "oh-my-lib") is None or fuzzy_score("zz", "oh-my-lib") <= 0
    items = [("frontend", "frontend"), ("backend", "backend"), ("infra", "infra")]
    ranked = [key for key, _ in filter_items("end", items)]
    assert ranked and set(ranked) <= {"frontend", "backend"}


def test_run_detects_package_json_and_makefile(make_repo):
    from omg.commands.run import detect_scripts
    path = make_repo("web", files={
        "package.json": json.dumps({"scripts": {"dev": "vite", "test": "vitest"}}),
        "Makefile": "build:\n\techo build\n.PHONY: build\n",
        "justfile": "lint:\n    ruff .\n",
    })
    scripts = detect_scripts(path)
    assert {"dev", "test", "build", "lint"} <= set(scripts)
    assert "vite" not in scripts["dev"]["command"] or "npm" in scripts["dev"]["command"]
    assert "make" in scripts["build"]["command"]
    assert "just" in scripts["lint"]["command"]


def test_init_scripts():
    from omg.commands.init import script
    for shell in ("bash", "zsh", "fish"):
        text = script(shell, executable="omg-bin")
        assert "OMG_SHELL_INTEGRATION=1" in text
        assert "autocomplete" in text
        assert "omg-bin" in text


def test_init_bash_is_valid_shell(run_omg):
    code, out, _ = run_omg("init", "bash")
    assert code == 0
    result = subprocess.run(["bash", "-n"], input=out, text=True, capture_output=True)
    assert result.returncode == 0, result.stderr


def test_doctor_reports_problems(run_omg, make_repo):
    path = make_repo("lonely", commits=2)
    git("branch", "feature", "HEAD~1", cwd=path)
    register(run_omg, path)
    code, out, err = run_omg("--json", "doctor")
    report = json.loads(out)
    findings = " ".join(m for _, m in report["repositories"]["lonely"])
    assert "no remote" in findings
    assert "feature" in findings
    code, out, _ = run_omg("doctor")
    assert code == 1 and "problem" in (out + _)
