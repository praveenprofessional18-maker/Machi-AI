import pytest

from machi_ai.storage import TaskStorage


@pytest.fixture
def storage(tmp_path):
    return TaskStorage(tmp_path / "machi.db")


def test_task_is_saved_and_updated(storage):
    task_id = storage.create_task("hello")
    storage.update_task(task_id, "completed", {"ok": True})

    task = storage.get_task(task_id)

    assert task["status"] == "completed"
    assert task["result"] == {"ok": True}


def test_messages_keep_order(storage):
    chat = storage.create_conversation("demo")
    storage.add_message(chat, "user", "one")
    storage.add_message(chat, "assistant", "two")

    assert [m["content"] for m in storage.get_messages(chat)] == ["one", "two"]


def test_invalid_role_is_rejected(storage):
    with pytest.raises(ValueError, match="role"):
        storage.add_message(storage.create_conversation(), "robot", "hi")