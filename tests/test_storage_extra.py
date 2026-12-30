import pytest

from machi_ai.storage import TaskStorage


def make(tmp_path):
    return TaskStorage(tmp_path / "machi.db")

def test_unknown_task_is_none(tmp_path):
    assert make(tmp_path).get_task(999) is None