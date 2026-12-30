import pytest

from machi_ai.storage import TaskStorage


def make(tmp_path):
    return TaskStorage(tmp_path / "machi.db")

def test_unknown_task_is_none(tmp_path):
    assert make(tmp_path).get_task(999) is None

def test_new_task_is_pending(tmp_path):
    db = make(tmp_path)
    assert db.get_task(db.create_task("x"))["status"] == "pending"

def test_new_task_has_no_result(tmp_path):
    db = make(tmp_path)
    assert db.get_task(db.create_task("x"))["result"] is None

def test_task_ids_are_unique(tmp_path):
    db = make(tmp_path)
    assert db.create_task("a") != db.create_task("b")

def test_blank_title_uses_default(tmp_path):
    db = make(tmp_path)
    chat = db.create_conversation("  ")
    assert db.get_conversation_title(chat) == "New conversation"

def test_title_can_change(tmp_path):
    db = make(tmp_path)
    chat = db.create_conversation("a")
    db.update_conversation_title(chat, "b")
    assert db.get_conversation_title(chat) == "b"

def test_message_limit_keeps_latest(tmp_path):
    db = make(tmp_path)
    chat = db.create_conversation()
    db.add_message(chat, "user", "old")
    db.add_message(chat, "user", "new")
    assert [m["content"] for m in db.get_messages(chat, 1)] == ["new"]

def test_missing_chat_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="does not exist"):
        make(tmp_path).add_message(999, "user", "hi")

def test_memory_round_trip(tmp_path):
    db = make(tmp_path)
    db.set_memory("city", "Chennai")
    assert db.get_memory("city") == "Chennai"

def test_memory_can_be_deleted(tmp_path):
    db = make(tmp_path)
    db.set_memory("k", "v")
    assert db.delete_memory("k") is True
    assert db.get_memory("k") is None