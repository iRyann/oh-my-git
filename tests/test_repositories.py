import json
import os

import pytest

import omg.core.repositories as repositories
from omg.core import paths
from omg.core.exceptions import (InvalidRepositoryDataStructureException, RepositoryAlreadyExistsException)


def write_register(data):
    os.makedirs(paths.omg_home(), exist_ok=True)
    with open(paths.repositories_path(), "w") as file:
        json.dump(data, file)


def test_nothing_is_written_on_import_or_read(omg_home):
    assert repositories.get_repositories() == {}
    assert not omg_home.exists()


def test_v1_register_is_migrated_and_backed_up(omg_home, tmp_path):
    v1 = {"api": {"author": "Ada", "path": str(tmp_path), "origin": "git@x:a/api.git", "tags": None, "icons": []}}
    write_register(v1)

    repository = repositories.get_repository("api")

    assert repository["tags"] == []
    assert repository["kind"] == "local" and repository["profile"] is None
    on_disk = json.loads((omg_home / "repositories.json").read_text())
    assert on_disk["schema_version"] == repositories.SCHEMA_VERSION
    assert on_disk["repositories"]["api"]["origin"] == "git@x:a/api.git"
    assert json.loads((omg_home / "repositories.v1.json").read_text()) == v1


def test_register_from_a_newer_omg_is_refused(omg_home):
    write_register({"schema_version": 99, "repositories": {}})
    with pytest.raises(InvalidRepositoryDataStructureException, match="newer omg"):
        repositories.get_repositories()


def test_missing_repositories_are_kept_until_explicitly_cleaned(tmp_path):
    repositories.add_repository("gone", {"path": str(tmp_path / "unmounted-drive" / "gone")})
    repositories.add_repository("here", {"path": str(tmp_path)})
    repositories.save_repositories()
    repositories.reset()

    assert set(repositories.get_repositories()) == {"gone", "here"}
    assert repositories.missing_repositories() == ["gone"]
    assert repositories.clean_repositories() == ["gone"]
    assert set(repositories.get_repositories()) == {"here"}


def test_resolve_prefers_the_deepest_repository(tmp_path):
    outer, inner = tmp_path / "mono", tmp_path / "mono" / "packages" / "lib"
    inner.mkdir(parents=True)
    repositories.add_repository("mono", {"path": str(outer)})
    repositories.add_repository("lib", {"path": str(inner)})

    assert repositories.resolve(str(inner / "src")) == "lib"
    assert repositories.resolve(str(outer / "docs")) == "mono"
    assert repositories.resolve(str(tmp_path / "monolith")) is None  # a prefix of the name is not a parent
    assert repositories.resolve("lib") == "lib"


def test_add_normalizes_and_validates(tmp_path):
    data = repositories.add_repository("a", {"path": str(tmp_path), "tags": None})
    assert data["tags"] == [] and data["icons"] == [] and data["added_at"] > 0
    with pytest.raises(RepositoryAlreadyExistsException):
        repositories.add_repository("a", {"path": str(tmp_path)})
    with pytest.raises(InvalidRepositoryDataStructureException):
        repositories.add_repository("b", {"path": str(tmp_path), "colour": "red"})


def test_rename_keeps_the_data(tmp_path):
    repositories.add_repository("old", {"path": str(tmp_path), "tags": ["x"]})
    repositories.rename_repository("old", "new")
    assert "old" not in repositories.get_repositories()
    assert repositories.get_repository("new")["tags"] == ["x"]
