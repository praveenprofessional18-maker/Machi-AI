import pytest

from machi_ai.tools import FileTools, ToolError, ToolResult, WorkspaceBoundary

def test_blank_path_is_rejected(tmp_path):
    with pytest.raises(ToolError):
        WorkspaceBoundary(tmp_path).resolve("  ")

def test_parent_path_is_blocked(tmp_path):
    with pytest.raises(ToolError, match="escapes"):
        WorkspaceBoundary(tmp_path / "w").resolve("../a.txt")

def test_workspace_is_created(tmp_path):
    WorkspaceBoundary(tmp_path / "new")
    assert (tmp_path / "new").is_dir()

def test_folder_is_created(tmp_path):
    FileTools(tmp_path).create_folder("a/b")
    assert (tmp_path / "a" / "b").is_dir()

def test_approved_write_overwrites(tmp_path):
    tools = FileTools(tmp_path)
    tools.write_file("a.txt", "one")
    tools.write_file("a.txt", "two", approved=True)
    assert tools.read_file("a.txt").data["content"] == "two"

def test_large_file_is_not_read(tmp_path):
    (tmp_path / "a.txt").write_text("12345", encoding="utf-8")
    with pytest.raises(ToolError, match="limit"):
        FileTools(tmp_path, max_file_bytes=2).read_file("a.txt")

def test_result_keeps_data():
    assert ToolResult("completed", "ok", data={"a": 1}).to_dict()["data"] == {"a": 1}