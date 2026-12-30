import pytest

from machi_ai.storage import TaskStorage


def make(tmp_path):
    return TaskStorage(tmp_path / "machi.db")

def test_unknown_task_is_none(tmp_path):
    assert make(tmp_path).get_task(999) is None

def test_new_task_is_pending(tmp_path):
    db = make(tmp_path)
    assert db.get_task(db.create_task("x"))["status"] == "pending"