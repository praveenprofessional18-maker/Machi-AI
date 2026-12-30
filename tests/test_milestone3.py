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


def test_router_natural_language_and_permission_flow() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        settings = Settings.load(Path(temp_dir), mode=OperatingMode.ULTRA_LITE)
        storage = TaskStorage(settings.database_path)
        engine = ToolEngine(settings.workspace_path)
        router = TaskRouter(storage, engine)
        created = router.execute_tool_request(
            "create file note.txt with content hello"
        )
        assert created.status == "completed"
        approval = router.execute_tool_request(
            "edit file note.txt with content changed"
        )
        assert approval.status == "approval_required"
        permission_id = approval.data["permission_id"]
        approved = router.approve_permission(permission_id)
        assert approved.status == "completed"
        assert (settings.workspace_path / "note.txt").read_text(encoding="utf-8") == "changed"
        assert storage.get_permission_request(permission_id)["status"] == "approved"


def test_server_tool_chat_and_task_progress() -> None:
    temp_dir = tempfile.TemporaryDirectory()
    settings = Settings.load(Path(temp_dir.name), mode=OperatingMode.ULTRA_LITE)
    settings = replace(settings, host="127.0.0.1", port=0, context_limit=2)
    storage = TaskStorage(settings.database_path)
    server = create_server(settings, storage, FakeProvider())
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    base_url = f"http://{host}:{port}"
    try:
        _, body = _post(f"{base_url}/api/conversations", {"title": "Tools"})
        conversation_id = json.loads(body)["conversation_id"]
        _, body = _post(
            f"{base_url}/api/chat",
            {"conversation_id": conversation_id, "message": "create folder demo"},
        )
        assert b'"status": "completed"' in body
        assert (settings.workspace_path / "demo").is_dir()
        _, body = _post(
            f"{base_url}/api/chat",
            {"conversation_id": conversation_id, "message":
             "create file note.txt with content first"},
        )
        assert b'"status": "completed"' in body
        _, body = _post(
            f"{base_url}/api/chat",
            {"conversation_id": conversation_id, "message":
             "edit file note.txt with content second"},
        )
        assert b'"status": "approval_required"' in body
        with urllib.request.urlopen(f"{base_url}/api/permissions", timeout=5) as response:
            permission_id = json.load(response)["permissions"][0]["id"]
        _, body = _post(
            f"{base_url}/api/permissions/{permission_id}/approve", {}
        )
        assert json.loads(body)["status"] == "completed"
        assert (settings.workspace_path / "note.txt").read_text(encoding="utf-8") == "second"
        with urllib.request.urlopen(f"{base_url}/api/tasks", timeout=5) as response:
            tasks = json.load(response)["tasks"]
        assert tasks[0]["status"] == "completed"
    finally:
        server.shutdown()
        server.server_close()
        temp_dir.cleanup()


def test_conversation_persists_after_server_restart() -> None:
    temp_dir = tempfile.TemporaryDirectory()
    settings = Settings.load(Path(temp_dir.name), mode=OperatingMode.ULTRA_LITE)
    settings = replace(settings, host="127.0.0.1", port=0)
    storage = TaskStorage(settings.database_path)
    server = create_server(settings, storage, FakeProvider())
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    base_url = f"http://{host}:{port}"
    try:
        _, body = _post(f"{base_url}/api/conversations", {"title": "Restart"})
        conversation_id = json.loads(body)["conversation_id"]
        storage.add_message(conversation_id, "user", "persist me")
    finally:
        server.shutdown()
        server.server_close()
    restarted = create_server(
        settings, TaskStorage(settings.database_path), FakeProvider()
    )
    thread = threading.Thread(target=restarted.serve_forever, daemon=True)
    thread.start()
    host, port = restarted.server_address
    base_url = f"http://{host}:{port}"
    try:
        with urllib.request.urlopen(
            f"{base_url}/api/conversations/{conversation_id}/messages", timeout=5
        ) as response:
            messages = json.load(response)["messages"]
        assert messages[0]["content"] == "persist me"
    finally:
        restarted.shutdown()
        restarted.server_close()
        temp_dir.cleanup()
