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
from machi_ai.inference import OllamaProvider, OllamaStatus
from machi_ai.brain import DigitalBrain
from machi_ai.server import create_server
from machi_ai.storage import TaskStorage


class FakeProvider:
    def __init__(self) -> None:
        self.messages: list[dict[str, str]] = []

    def detect(self) -> dict[str, Any]:
        return OllamaStatus(True, True, ("test-model",), None)

    def stream_chat(
        self, messages: list[dict[str, str]], model: str | None = None
    ) -> Any:
        self.messages = messages
        yield "A "
        yield "real "
        yield "test response."


def _post(url: str, payload: dict[str, Any]) -> tuple[int, bytes]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return response.status, response.read()


def _server() -> tuple[Any, FakeProvider, str]:
    temp_dir = tempfile.TemporaryDirectory()
    settings = Settings.load(Path(temp_dir.name), mode=OperatingMode.ULTRA_LITE)
    settings = replace(settings, host="127.0.0.1", port=0, context_limit=2)
    storage = TaskStorage(settings.database_path)
    provider = FakeProvider()
    server = create_server(settings, storage, provider)
    server.temp_dir = temp_dir
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, provider, f"http://{host}:{port}"


def test_web_status_and_static_endpoint() -> None:
    server, _, base_url = _server()
    try:
        with urllib.request.urlopen(f"{base_url}/", timeout=5) as response:
            assert response.status == 200
            assert b"MACHI AI" in response.read()
        with urllib.request.urlopen(f"{base_url}/api/status", timeout=5) as response:
            status = json.load(response)
        assert status["inference"]["available"] is True
        assert status["hardware"]["mode"] in {
            "ultra_lite", "lite", "standard", "pro"
        }
        assert status["agents"]["available"] == 3
        assert status["usage"]["ram_used_percent"] >= 0
    finally:
        server.shutdown()
        server.server_close()
        server.temp_dir.cleanup()


def test_chat_stream_persists_conversation() -> None:
    server, provider, base_url = _server()
    try:
        _, body = _post(f"{base_url}/api/conversations", {"title": "Test"})
        conversation_id = json.loads(body)["conversation_id"]
        status, body = _post(
            f"{base_url}/api/chat",
            {"conversation_id": conversation_id, "message": "Hello"},
        )
        assert status == 200
        assert b'"content": "A "' in body
        assert b'"content": "real "' in body
        assert b'"content": "test response."' in body
        assert provider.messages[0]["role"] == "system"
        assert "MACHI AI" in provider.messages[0]["content"]
        assert "Tanglish" in provider.messages[0]["content"]
        assert provider.messages[-1]["content"] == "Hello"
        with urllib.request.urlopen(
            f"{base_url}/api/conversations/{conversation_id}/messages", timeout=5
        ) as response:
            messages = json.load(response)["messages"]
        assert [item["role"] for item in messages] == ["user", "assistant"]
        assert messages[-1]["content"] == "A real test response."
    finally:
        server.shutdown()
        server.server_close()
        server.temp_dir.cleanup()
