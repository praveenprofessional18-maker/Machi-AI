from __future__ import annotations

import base64
import http.client
import json
import tempfile
import threading
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from machi_ai.browser import BrowserAutomation
from machi_ai.config import Settings
from machi_ai.documents import DocumentEngine
from machi_ai.hardware import OperatingMode
from machi_ai.server import create_server
from machi_ai.storage import TaskStorage
from machi_ai.tools import ToolError


class FakeProvider:
    def detect(self) -> Any:
        return type("Status", (), {"to_dict": lambda self: {
            "available": True, "executable": True, "models": ["test"], "error": None
        }})()

    def stream_chat(self, messages: list[dict[str, str]], model: str | None = None) -> Any:
        yield "fake"


def _post(url: str, payload: dict[str, Any], origin: str | None = None) -> tuple[int, bytes]:
    headers = {"Content-Type": "application/json"}
    if origin:
        headers["Origin"] = origin
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return response.status, response.read()


def _server() -> tuple[Any, Settings, str]:
    temp_dir = tempfile.TemporaryDirectory()
    settings = Settings.load(Path(temp_dir.name), mode=OperatingMode.ULTRA_LITE)
    settings = replace(settings, host="127.0.0.1", port=0)
    storage = TaskStorage(settings.database_path)
    server = create_server(settings, storage, FakeProvider())
    server.temp_dir = temp_dir
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, settings, f"http://{host}:{port}"


def test_document_upload_analysis_and_report() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        engine = DocumentEngine(Path(temp_dir))
        engine.upload("notes.txt", "MACHI memory test\nSecond line")
        analysis = engine.analyse("notes.txt")
        assert analysis.summary["words"] == 5
        report = engine.generate_report("notes.txt")
        assert report.status == "completed"
        assert "Document Report" in report.data["report"]
        engine.upload("data.csv", "name,value\nalpha,1\nbeta,2")
        csv_analysis = engine.analyse("data.csv")
        assert csv_analysis.summary["rows"] == 3
        engine.upload("data.json", '{"name":"MACHI","ok":true}')
        json_analysis = engine.analyse("data.json")
        assert "name" in json_analysis.summary["preview"]


def test_document_upload_rejects_traversal_and_invalid_extension() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        engine = DocumentEngine(Path(temp_dir))
        with pytest.raises(ToolError, match="directories"):
            engine.upload("../outside.txt", "unsafe")
        with pytest.raises(ToolError, match="extension"):
            engine.upload("script.exe", "unsafe")


def test_browser_optional_provider_is_clear_when_unavailable() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        browser = BrowserAutomation(Path(temp_dir))
        status = browser.detect()
        assert status.available is False
        assert status.error
        result = browser.analyse("http://127.0.0.1:8000")
        assert result.status == "unavailable"
        with pytest.raises(ToolError, match="approval"):
            browser.analyse("https://example.com")


def test_server_document_human_and_avatar_endpoints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    avatar = Path(__file__).parents[1] / "machi_ai" / "web" / "assets" / "machi-avatar.webp"
    original_avatar = avatar.read_bytes()
    monkeypatch.chdir(tempfile.gettempdir())
    server, settings, base_url = _server()
    try:
        with urllib.request.urlopen(f"{base_url}/", timeout=5) as response:
            assert b"HUMAN MODE" in response.read()
        with urllib.request.urlopen(f"{base_url}/api/human/status", timeout=5) as response:
            human = json.load(response)
        assert human["stt"]["available"] is False
        assert human["avatar"] == "/assets/machi-avatar.webp"
        assert human["language"] == "tanglish"
        assert human["three"]["available"] is False
        assert human["three"]["fallback"] == "2d"
        assert "3D model" in human["three"]["reason"]
        _, body = _post(
            f"{base_url}/api/documents/upload",
            {"filename": "notes.md", "content": "# MACHI\nActual test"},
        )
        assert json.loads(body)["status"] == "completed"
        _, body = _post(
            f"{base_url}/api/documents/analyse",
            {"filename": "notes.md"},
        )
        assert json.loads(body)["summary"]["words"] == 3
        _, body = _post(
            f"{base_url}/api/documents/report",
            {"filename": "notes.md"},
        )
        assert json.loads(body)["status"] == "completed"
        webp = original_avatar
        data_url = "data:image/webp;base64," + base64.b64encode(webp).decode("ascii")
        _, body = _post(f"{base_url}/api/assets/avatar", {"data_url": data_url})
        assert json.loads(body)["status"] == "completed"
        with urllib.request.urlopen(f"{base_url}/assets/machi-avatar.webp", timeout=5) as response:
            assert response.status == 200
            assert response.headers["Content-Type"] == "image/webp"
        with urllib.request.urlopen(f"{base_url}/human.js", timeout=5) as response:
            assert b"MachiHumanMode" in response.read()
        with urllib.request.urlopen(f"{base_url}/", timeout=5) as response:
            assert b'id="machi-character"' in response.read()
    finally:
        server.shutdown()
        server.server_close()
        server.temp_dir.cleanup()
        avatar.write_bytes(original_avatar)


def test_server_serves_animated_avatar_assets() -> None:
    server, _, base_url = _server()
    try:
        for path, marker in (
            ("/avatar/avatar.js", b"MachiAvatar"),
            ("/avatar/avatar.css", b"machi-avatar"),
            ("/avatar/assets/poses.png", None),
            ("/avatar/assets/avatar.png", None),
        ):
            with urllib.request.urlopen(f"{base_url}{path}", timeout=5) as response:
                assert response.status == 200
                content = response.read()
                if marker:
                    assert marker in content
                else:
                    assert len(content) > 100
    finally:
        server.shutdown()
        server.server_close()
        server.temp_dir.cleanup()


def test_living_ui_and_voice_studio_assets() -> None:
    server, _, base_url = _server()
    try:
        with urllib.request.urlopen(f"{base_url}/", timeout=5) as response:
            index = response.read()
        assert b'living-avatar-button' in index
        assert b'ai-core' in index
        assert b'voice-studio' in index
        assert b'machi-character' in index
        with urllib.request.urlopen(f"{base_url}/style.css", timeout=5) as response:
            style = response.read()
        assert b'ai-core-orbit' in style
        assert b'living-avatar-button' in style
        with urllib.request.urlopen(f"{base_url}/human.js", timeout=5) as response:
            human_js = response.read()
        assert b'MACHI_VOICE_SETTINGS' not in human_js or b'voice.settings' in human_js
        assert b'voiceStudioOpen' in human_js
        assert b'SpeechSynthesisUtterance' in human_js
        assert b'echoCancellation' in human_js
    finally:
        server.shutdown()
        server.server_close()
        server.temp_dir.cleanup()


def test_app_core_and_voice_state_wiring() -> None:
    server, _, base_url = _server()
    try:
        with urllib.request.urlopen(f"{base_url}/app.js", timeout=5) as response:
            app_js = response.read()
        assert b'setCoreState' in app_js
        assert b'"thinking"' in app_js
        assert b'"generating"' in app_js
        assert b'"completed"' in app_js
        assert b'"error"' in app_js
    finally:
        server.shutdown()
        server.server_close()
        server.temp_dir.cleanup()


def test_server_rejects_unapproved_origin() -> None:
    server, _, base_url = _server()
    try:
        host, port_text = base_url.rsplit(":", 1)
        connection = http.client.HTTPConnection(host.replace("http://", ""), int(port_text), timeout=5)
        connection.request(
            "POST",
            "/api/conversations",
            body='{"title":"Origin"}',
            headers={
                "Content-Type": "application/json",
                "Origin": "http://evil.example",
            },
        )
        response = connection.getresponse()
        assert response.status == 403
        connection.close()
    finally:
        server.shutdown()
        server.server_close()
        server.temp_dir.cleanup()
