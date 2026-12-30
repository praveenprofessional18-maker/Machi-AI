import pytest

from machi_ai.tools import FileTools, ToolError, ToolResult


def test_write_then_read(tmp_path):
    tools = FileTools(tmp_path)
    tools.write_file("note.txt", "hello")

    assert tools.read_file("note.txt").data["content"] == "hello"


def test_overwrite_needs_approval(tmp_path):
    tools = FileTools(tmp_path)
    tools.write_file("note.txt", "one")

    assert tools.write_file("note.txt", "two").status == "approval_required"
    assert tools.read_file("note.txt").data["content"] == "one"


def test_missing_file_is_an_error(tmp_path):
    with pytest.raises(ToolError, match="does not exist"):
        FileTools(tmp_path).read_file("nope.txt")


def test_result_omits_empty_fields():
    assert ToolResult("completed", "ok").to_dict() == {"status": "completed", "message": "ok"}