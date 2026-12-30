from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class STTStatus:
    available: bool
    configured: bool
    error: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "configured": self.configured,
            "error": self.error,
        }


class LocalSTTProvider:
    def __init__(self, url: str | None, timeout: float = 20.0) -> None:
        self.url = url.rstrip("/") if url else None
        self.timeout = timeout

    def detect(self) -> STTStatus:
        if not self.url:
            return STTStatus(False, False, "No local STT endpoint configured")
        try:
            request = urllib.request.Request(self.url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=1.5) as response:
                return STTStatus(response.status == 200, True, None)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return STTStatus(False, True, str(exc))

    def transcribe(self, audio_base64: str, language: str = "en-US") -> str:
        if not self.url:
            raise RuntimeError("No local STT endpoint configured")
        payload = json.dumps({
            "audio_base64": audio_base64,
            "language": language,
        }).encode("utf-8")
        request = urllib.request.Request(
            self.url,
            data=payload,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.load(response)
            text = result.get("text")
            if not isinstance(text, str) or not text.strip():
                raise RuntimeError("Local STT returned no text")
            return text.strip()
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Local STT request failed: {exc}") from exc
