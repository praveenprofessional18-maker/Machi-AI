from __future__ import annotations

import json
import os
import tempfile
import threading
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from machi_ai.config import Settings
from machi_ai.hardware import OperatingMode
from machi_ai.routing import TaskRouter
from machi_ai.server import create_server
from machi_ai.storage import TaskStorage
from machi_ai.tools import ToolEngine, ToolError


class FakeProvider:
    def detect(self) -> Any:
        return type("Status", (), {"to_dict": lambda self: {
            "available": True, "executable": True, "models": ["test"], "error": None
        }})()

    def stream_chat(self, messages: list[dict[str, str]], model: str | None = None) -> Any:
        yield "fake"


def _post(url: str, payload: dict[str, Any]) -> tuple[int, bytes]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return response.status, response.read()


def test_file_tools_create_read_and_edit_with_approval() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        workspace = Path(temp_dir) / "workspace"
        engine = ToolEngine(workspace)
        engine.execute({"action": "create_folder", "path": "project"})
        engine.execute({
            "action": "write_file", "path": "project/note.txt", "content": "first"
        })
        read = engine.execute({"action": "read_file", "path": "project/note.txt"})
        assert read.data["content"] == "first"
        listing = engine.execute({"action": "list_files", "path": "project"})
        assert listing.data["entries"][0]["name"] == "note.txt"
        search = engine.execute({
            "action": "search_files", "query": "first", "path": "project"
        })
        assert search.data["matches"][0]["text"] == "first"
        approval = engine.execute({
            "action": "write_file", "path": "project/note.txt", "content": "second"
        })
        assert approval.status == "approval_required"
        engine.execute({
            "action": "write_file", "path": "project/note.txt", "content": "second"
        }, approved=True)
        assert (workspace / "project/note.txt").read_text(encoding="utf-8") == "second"


def test_workspace_rejects_traversal_and_symlink_escape() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        workspace = root / "workspace"
        outside = root / "outside"
        outside.mkdir()
        engine = ToolEngine(workspace)
        with pytest.raises(ToolError, match="escapes"):
            engine.execute({"action": "read_file", "path": "../outside/secret.txt"})
        link = workspace / "escape"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError:
            pytest.skip("Symlink creation is unavailable")
        with pytest.raises(ToolError, match="Symlink"):
            engine.execute({"action": "read_file", "path": "escape/secret.txt"})


def test_typed_command_allowlist_and_limits() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        engine = ToolEngine(Path(temp_dir))
        version = engine.execute({
            "action": "run_command", "command": "python", "arguments": []
        })
        assert version.status == "completed"
        assert "Python" in version.data["output"]
        with pytest.raises(ToolError, match="not allowlisted"):
            engine.execute({
                "action": "run_command", "command": "cmd", "arguments": []
            })
        with pytest.raises(ToolError, match="does not accept"):
            engine.execute({
                "action": "run_command", "command": "python", "arguments": ["-c", "print(1)"]
            })


def test_delete_file_requires_explicit_approval() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        engine = ToolEngine(Path(temp_dir))
        engine.execute({
            "action": "write_file", "path": "remove.txt", "content": "remove me"
        })
        approval = engine.execute({"action": "delete_file", "path": "remove.txt"})
        assert approval.status == "approval_required"
        assert engine.parse_natural_language("delete file remove.txt") == {
            "action": "delete_file",
            "path": "remove.txt",
        }
        engine.execute({"action": "delete_file", "path": "remove.txt"}, approved=True)
        assert not (Path(temp_dir) / "remove.txt").exists()
