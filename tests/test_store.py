import json
import os
import threading

import pytest

from omg.core import store
from omg.core.exceptions import CorruptedDataException


def test_missing_and_empty_files_give_the_default(tmp_path):
    path = tmp_path / "data.json"
    assert store.read_json(str(path), {"a": 1}) == {"a": 1}
    path.write_text("   \n")
    assert store.read_json(str(path), []) == []


def test_write_is_readable_and_leaves_no_temporary_file(tmp_path):
    path = tmp_path / "nested" / "data.json"
    store.write_json(str(path), {"é": [1, 2]})
    assert json.loads(path.read_text(encoding="utf-8")) == {"é": [1, 2]}
    assert sorted(os.listdir(path.parent)) == ["data.json", "data.json.lock"]


def test_corrupted_file_is_kept_aside_and_never_overwritten(tmp_path):
    path = tmp_path / "data.json"
    path.write_text('{"broken": ')
    with pytest.raises(CorruptedDataException, match="not valid JSON"):
        store.read_json(str(path), {})
    backups = [name for name in os.listdir(tmp_path) if name.startswith("data.json.corrupted-")]
    assert len(backups) == 1
    assert (tmp_path / backups[0]).read_text() == '{"broken": '
    assert not path.exists()


def test_failed_serialization_keeps_the_previous_content(tmp_path):
    path = tmp_path / "data.json"
    store.write_json(str(path), {"ok": True})
    with pytest.raises(TypeError):
        store.write_json(str(path), {"not serializable": object()})
    assert json.loads(path.read_text()) == {"ok": True}
    assert sorted(os.listdir(tmp_path)) == ["data.json", "data.json.lock"]


def test_concurrent_writers_never_produce_invalid_json(tmp_path):
    path = str(tmp_path / "data.json")
    errors = []

    def writer(index):
        try:
            for round_ in range(20):
                store.write_json(path, {"writer": index, "round": round_, "payload": "x" * 5000})
        except Exception as error:  # pragma: no cover - reported below
            errors.append(error)

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    assert json.loads(open(path).read())["payload"] == "x" * 5000
