import pytest

from machi_ai.tools import FileTools, ToolError, ToolResult, WorkspaceBoundary

def test_blank_path_is_rejected(tmp_path):
    with pytest.raises(ToolError):
        WorkspaceBoundary(tmp_path).resolve("  ")

def test_parent_path_is_blocked(tmp_path):
    with pytest.raises(ToolError, match="escapes"):
        WorkspaceBoundary(tmp_path / "w").resolve("../a.txt")