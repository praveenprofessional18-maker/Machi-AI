import pytest

from machi_ai.tools import FileTools, ToolError, ToolResult, WorkspaceBoundary

def test_blank_path_is_rejected(tmp_path):
    with pytest.raises(ToolError):
        WorkspaceBoundary(tmp_path).resolve("  ")