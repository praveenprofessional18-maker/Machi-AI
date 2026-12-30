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


def test_conversation_context_is_bounded() -> None:
    server, provider, base_url = _server()
    try:
        _, body = _post(f"{base_url}/api/conversations", {"title": "Bounded"})
        conversation_id = json.loads(body)["conversation_id"]
        storage = server.storage
        storage.add_message(conversation_id, "user", "old")
        storage.add_message(conversation_id, "assistant", "old answer")
        _post(
            f"{base_url}/api/chat",
            {"conversation_id": conversation_id, "message": "new"},
        )
        assert [item["content"] for item in provider.messages] == [
            provider.messages[0]["content"],
            "old answer",
            "new",
        ]
        assert provider.messages[0]["role"] == "system"
    finally:
        server.shutdown()
        server.server_close()
        server.temp_dir.cleanup()


def test_digital_brain_understands_distinct_requests() -> None:
    brain = DigitalBrain()
    arithmetic = brain.understand("Calculate 25 + 75.", "english")
    tamil = brain.understand("Linux-ஐ தமிழ் விளக்கம் செய்", "tamil")
    tanglish = brain.understand("En laptop slow ah irukku, why?", "tanglish")
    assert arithmetic.intent == "conversation"
    assert arithmetic.language == "english"
    assert tamil.language == "tamil"
    assert tanglish.language == "tanglish"
    assert brain.relevant_memory(
        "What is my name?",
        [{"key": "preferred_name", "value": "Arun"}],
    )[0]["value"] == "Arun"


def test_dynamic_prompt_contains_no_repeated_reply_templates() -> None:
    from machi_ai.server import MACHI_SYSTEM_PROMPT

    assert "Naan nalla irukken" not in MACHI_SYSTEM_PROMPT
    assert "Vanakkam" not in MACHI_SYSTEM_PROMPT
    assert "Answer the actual user question" in MACHI_SYSTEM_PROMPT


def test_lightweight_model_selection_and_memory_context() -> None:
    provider = OllamaProvider(preferred_model="qwen2.5:0.5b")
    assert provider._select_lightweight_model(
        ("llama3.2:3b", "qwen2.5:0.5b", "phi3:2b")
    ) == "qwen2.5:0.5b"

    server, provider, base_url = _server()
    try:
        _, body = _post(f"{base_url}/api/conversations", {"title": "Memory"})
        conversation_id = json.loads(body)["conversation_id"]
        _post(
            f"{base_url}/api/chat",
            {"conversation_id": conversation_id, "message": "My name is Arun."},
        )
        assert server.storage.get_memory("preferred_name") == "Arun"
        assert server.storage.get_conversation_title(conversation_id) == "Memory"
        _, previous_body = _post(
            f"{base_url}/api/chat",
            {"conversation_id": conversation_id, "message": "What was my previous question?"},
        )
        assert b"My name is Arun" in previous_body
        _post(
            f"{base_url}/api/chat",
            {"conversation_id": conversation_id, "message": "Correct preferred_name to Bala."},
        )
        assert server.storage.get_memory("preferred_name") == "Bala"
        _post(
            f"{base_url}/api/chat",
            {"conversation_id": conversation_id, "message": "Forget preferred_name"},
        )
        assert server.storage.get_memory("preferred_name") is None
    finally:
        server.shutdown()
        server.server_close()
        server.temp_dir.cleanup()


def test_live_ollama_inference_when_model_available() -> None:
    provider = OllamaProvider(
        os.environ.get("MACHI_OLLAMA_URL", "http://127.0.0.1:11434"),
        timeout=10,
        context_limit=4,
    )
    status = provider.detect()
    if not status.available:
        pytest.skip(f"Ollama unavailable: {status.error}")
    model = os.environ.get("MACHI_OLLAMA_MODEL") or (
        status.models[0] if status.models else None
    )
    if not model:
        pytest.skip("Ollama is available but no model is installed")
    response = "".join(provider.stream_chat(
        [{"role": "user", "content": "Reply with exactly: MACHI OK"}],
        model,
    ))
    assert response.strip()
