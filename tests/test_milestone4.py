from __future__ import annotations

import json
import tempfile
import threading
import urllib.error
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
from machi_ai.tools import ToolEngine
from machi_ai.website import WebsiteEngine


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


def test_portfolio_generation_validation_and_preview() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        engine = WebsiteEngine(Path(temp_dir))
        spec = engine.parse_natural_language(
            "create a portfolio website called Alex with sections about, projects and contact"
        )
        assert spec is not None
        assert spec.website_type == "portfolio"
        assert spec.title == "Alex"
        assert spec.sections == ("About", "Projects", "Contact")
        result = engine.generate(spec)
        assert result.status == "completed"
        project = Path(result.data["project_path"])
        assert sorted(path.name for path in project.iterdir()) == [
            "index.html", "script.js", "styles.css"
        ]
        assert engine.validate(project)["status"] == "valid"
        with urllib.request.urlopen(result.data["preview_url"], timeout=5) as response:
            assert response.status == 200
            assert b"Alex" in response.read()
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(result.data["preview_url"] + "api/status", timeout=5)
        assert exc.value.code == 404
        assert engine.previews.stop(result.data["preview_id"])


def test_existing_project_requires_approval() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        engine = WebsiteEngine(Path(temp_dir))
        spec = engine.parse_natural_language("create portfolio website called Alex")
        assert spec is not None
        first = engine.generate(spec)
        assert first.status == "completed"
        engine.previews.stop(first.data["preview_id"])
        second = engine.generate(spec)
        assert second.status == "approval_required"
        approved = engine.generate(spec, approved=True)
        assert approved.status == "completed"
        engine.previews.stop(approved.data["preview_id"])


def test_router_and_server_create_real_website() -> None:
    temp_dir = tempfile.TemporaryDirectory()
    settings = Settings.load(Path(temp_dir.name), mode=OperatingMode.ULTRA_LITE)
    settings = replace(settings, host="127.0.0.1", port=0)
    storage = TaskStorage(settings.database_path)
    router = TaskRouter(storage, ToolEngine(settings.workspace_path), WebsiteEngine(
        settings.workspace_path
    ))
    result = router.execute_website_request(
        "create portfolio website called Router Test"
    )
    assert result is not None
    assert result.status == "completed"
    assert Path(result.data["project_path"]).joinpath("index.html").is_file()
    router.website_engine.previews.stop(result.data["preview_id"])

    server = create_server(settings, storage, FakeProvider())
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    base_url = f"http://{host}:{port}"
    try:
        _, body = _post(f"{base_url}/api/conversations", {"title": "Website"})
        conversation_id = json.loads(body)["conversation_id"]
        _, body = _post(
            f"{base_url}/api/chat",
            {"conversation_id": conversation_id,
             "message": "create landing website called Server Test"},
        )
        payload = json.loads(body.decode("utf-8").split("\n\n")[0][6:])
        assert payload["status"] == "completed"
        assert payload["data"]["preview_url"].startswith("http://127.0.0.1:")
        with urllib.request.urlopen(payload["data"]["preview_url"], timeout=5) as response:
            assert response.status == 200
        with urllib.request.urlopen(f"{base_url}/api/previews", timeout=5) as response:
            previews = json.load(response)["previews"]
        assert len(previews) >= 1
    finally:
        server.shutdown()
        server.server_close()
        temp_dir.cleanup()
