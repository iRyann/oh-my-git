import json
import os
import stat

import pytest

import omg.core.repositories as repositories
from omg.core.selector import Selector, SelectorError


@pytest.fixture
def register_three(tmp_path):
    for name, tags, profile in (("api", ["work", "backend"], "work"), ("web", ["work"], None), ("blog", ["perso"], "perso")):
        (tmp_path / name).mkdir()
        repositories.add_repository(name, {"path": str(tmp_path / name), "tags": tags, "profile": profile})
    return repositories.get_repositories()


# --------------------------------------------------------------------------- #
# selector
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("tokens, expected", [
    ([], ["api", "web", "blog"]),
    (["api", "blog"], ["api", "blog"]),
    (["a*"], ["api"]),
    (["tag:work"], ["api", "web"]),
    (["tag:work", "tag:perso"], ["api", "web", "blog"]),           # same key: OR
    (["tag:work", "profile:work"], ["api"]),                         # different keys: AND
    (["tag:!backend"], ["web", "blog"]),                             # negation
    (["name:b*"], ["blog"]),
    (["@all"], ["api", "web", "blog"]),
])
def test_selector(register_three, tokens, expected):
    assert Selector.parse(tokens).select(register_three) == expected


def test_selector_path_and_state(register_three, tmp_path):
    assert Selector.parse([f"path:{tmp_path}/web"]).select(register_three) == ["web"]
    states = lambda names: {"api": "dirty", "web": "clean", "blog": "dirty"}
    assert Selector.parse(["state:dirty"]).select(register_three, states) == ["api", "blog"]
    assert Selector.parse(["@attention"]).select(register_three, states) == ["api", "blog"]


def test_selector_errors(register_three):
    with pytest.raises(SelectorError, match="does not exist"):
        Selector.parse(["nope"]).select(register_three)
    with pytest.raises(SelectorError, match="unknown state"):
        Selector.parse(["state:sleepy"])
    with pytest.raises(SelectorError, match="unknown shortcut"):
        Selector.parse(["@nope"])
    assert Selector.parse([]).select(register_three, default_all=False) == []


# --------------------------------------------------------------------------- #
# commands: json, plugins, help
# --------------------------------------------------------------------------- #
def test_json_output(run_omg, make_repo):
    path = make_repo("api")
    run_omg("find", path, "-q")
    code, out, _ = run_omg("--json", "list")
    data = json.loads(out)
    assert code == 0 and data[0]["alias"] == "api"
    assert data[0]["status"]["state"] == "clean" and data[0]["status"]["last_commit"]["subject"] == "commit 0"

    code, out, _ = run_omg("--json", "info", "api", "--offline")
    assert json.loads(out)["commit_count"] == 1


def test_json_is_refused_by_commands_that_do_not_support_it(run_omg):
    code, _, err = run_omg("--json", "help")
    assert code == 1 and "does not support --json" in err


def test_declarative_plugin(run_omg, omg_home):
    plugins = omg_home / "plugins"
    plugins.mkdir(parents=True)
    (plugins / "hello.py").write_text(
        "from omg.core.command import Command\n"
        "class Hello(Command):\n"
        "    name = 'hello'\n    help = 'Say hello'\n    json_capable = True\n"
        "    def configure(self, parser):\n        parser.add_argument('who')\n"
        "    def run(self, ctx, args):\n        return {'greeting': 'hi ' + args.who}\n"
        "    def render(self, ctx, result):\n        print(result['greeting'])\n"
        "COMMAND = Hello()\n")
    assert run_omg("hello", "you")[1] == "hi you\n"
    assert json.loads(run_omg("--json", "hello", "you")[1]) == {"greeting": "hi you"}
    assert "Say hello" in run_omg()[1]                       # dashboard, "Plugins" section
    assert "usage: omg hello" in run_omg("help", "hello")[1]


def test_entry_point_plugins(run_omg, monkeypatch):
    from omg.core.command import Command
    import omg.modules as modules

    class Shout(Command):
        name = "shout"
        def run(self, ctx, args):
            return "HEY"

    class FakeEntry:
        name = "shout"
        def load(self):
            return Shout
    monkeypatch.setattr(modules, "_plugin_entry_points", lambda: [FakeEntry()])
    assert run_omg("shout")[1] == "HEY\n"


def test_command_aliases(run_omg, make_repo):
    run_omg("find", make_repo("api"), "-q")
    assert "api" in run_omg("ls-repos")[1]


def test_help_of_every_command(run_omg):
    from omg.modules import list_commands
    for command in list_commands():
        code, out, err = run_omg("help", command.name)
        assert code == 0, (command.name, err)
        assert f"omg {command.name}" in out


# --------------------------------------------------------------------------- #
# completion
# --------------------------------------------------------------------------- #
def test_completion(run_omg, make_repo):
    run_omg("find", make_repo("api"), "-q")
    run_omg("tag", "api", "--add", "work")
    complete = lambda *words: run_omg("autocomplete", str(len(words)), "omg", *words)[1].split()

    assert "list" in complete("")
    assert "--json" in complete("--")
    assert complete("info", "") == ["api"]
    assert complete("info", "api", "") == []
    assert "tag:" in complete("pull", "") and "api" in complete("pull", "")
    assert complete("pull", "tag:") == ["tag:work"]
    assert complete("list", "--sort", "") == ["name", "recent", "status"]
    assert "--dirty" in complete("list", "--d")
    assert complete("config", "theme", "") == ["mocha", "macchiato", "frappe", "latte"]


# --------------------------------------------------------------------------- #
# hooks
# --------------------------------------------------------------------------- #
def test_shell_hooks_receive_the_event(run_omg, make_repo, omg_home, tmp_path):
    hooks_dir = omg_home / "hooks"
    hooks_dir.mkdir(parents=True)
    log = tmp_path / "events.log"
    hook = hooks_dir / "post_register"
    hook.write_text(f"#!/bin/sh\necho \"$OMG_EVENT $OMG_REPO $(cat)\" >> {log}\n")
    hook.chmod(hook.stat().st_mode | stat.S_IEXEC)

    run_omg("find", make_repo("api"), "-q")

    line = log.read_text()
    assert line.startswith("post_register api ")
    assert json.loads(line.split(" ", 2)[2])["alias"] == "api"
