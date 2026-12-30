from __future__ import annotations

import json
import os
import re
import shutil
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Iterator


class InferenceError(RuntimeError):
    pass


@dataclass(frozen=True)
class OllamaStatus:
    available: bool
    executable: bool
    models: tuple[str, ...]
    error: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "executable": self.executable,
            "models": list(self.models),
            "error": self.error,
        }


class OllamaProvider:
    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        timeout: float = 30.0,
        context_limit: int = 12,
        preferred_model: str | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.context_limit = context_limit
        self.preferred_model = preferred_model
        self._request_lock = threading.Lock()

    def detect(self) -> OllamaStatus:
        executable = shutil.which("ollama") is not None
        try:
            request = urllib.request.Request(
                f"{self.base_url}/api/tags",
                headers={"Accept": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=1.5) as response:
                payload = json.load(response)
            models = tuple(
                sorted(
                    model["name"]
                    for model in payload.get("models", [])
                    if isinstance(model, dict) and isinstance(model.get("name"), str)
                )
            )
            return OllamaStatus(True, executable, models, None)
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            detail = str(exc).strip() or exc.__class__.__name__
            return OllamaStatus(False, executable, (), detail)

    @staticmethod
    def _select_lightweight_model(models: tuple[str, ...]) -> str | None:
        if not models:
            return None
        ordered = sorted(models, key=lambda name: (
            0 if "qwen" in name.lower() and "0.5b" in name.lower() else 1,
            OllamaProvider._model_size(name),
            name.lower(),
        ))
        return ordered[0]

    @staticmethod
    def _model_size(name: str) -> float:
        match = re.search(r"(?<!\d)(\d+(?:\.\d+)?)b(?!\d)", name.lower())
        return float(match.group(1)) if match else 1000.0

    def stream_chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
    ) -> Iterator[str]:
        selected = model or self.preferred_model or os.environ.get("MACHI_OLLAMA_MODEL")
        if not selected:
            status = self.detect()
            selected = self._select_lightweight_model(status.models)
        if not selected:
            raise InferenceError("No Ollama model selected or available")
        payload = {
            "model": selected,
            "messages": (
                [item for item in messages if item.get("role") == "system"]
                + [
                    item for item in messages
                    if item.get("role") != "system"
                ][-self.context_limit :]
            ),
            "stream": True,
            "options": {"num_ctx": 2048},
        }
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/x-ndjson"},
            method="POST",
        )
        try:
            last_error: Exception | None = None
            for attempt in range(2):
                try:
                    with self._request_lock:
                        with urllib.request.urlopen(request, timeout=self.timeout) as response:
                            for raw_line in response:
                                if not raw_line.strip():
                                    continue
                                item = json.loads(raw_line)
                                message = item.get("message", {})
                                content = message.get("content") if isinstance(message, dict) else None
                                if content:
                                    yield str(content)
                                if item.get("error"):
                                    raise InferenceError(str(item["error"]))
                                if item.get("done"):
                                    return
                    return
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    last_error = exc
                    if attempt == 0:
                        continue
            if last_error is not None:
                raise InferenceError(f"Ollama request failed: {last_error}") from last_error
        except urllib.error.HTTPError as exc:
            raise InferenceError(f"Ollama HTTP {exc.code}: {exc.reason}") from exc
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise InferenceError(f"Ollama request failed: {exc}") from exc
