from __future__ import annotations

import json
import base64
import binascii
import re
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlparse

from .config import Settings
from .browser import BrowserAutomation
from .documents import DocumentEngine
from .hardware import detect_hardware, detect_resource_usage
from .inference import InferenceError, OllamaProvider
from .human import LocalSTTProvider
from .brain import DigitalBrain
from .routing import TaskRouter
from .storage import TaskStorage
from .tools import ToolEngine, ToolError, ToolResult
from .website import WebsiteEngine


APPLICATION_DIR = Path(__file__).resolve().parent
WEB_ROOT = APPLICATION_DIR / "web"
AVATAR_PATH = WEB_ROOT / "assets" / "machi-avatar.webp"
MACHI_SYSTEM_PROMPT = (
    "You are MACHI AI, a local personal assistant. Answer the actual user question "
    "directly and accurately. Do not repeat an earlier answer if the question changes. "
    "Use natural English for English, natural Tamil for Tamil, and natural Tanglish "
    "(Tamil words written in Latin letters) for Tanglish requests. Match the user's "
    "language only when clear. Reason explicitly from the supplied context, ask one "
    "brief clarification if a reference is genuinely ambiguous, and never invent "
    "tools, actions, files, memory, or results."
)


class ChatProvider(Protocol):
    def stream_chat(
        self, messages: list[dict[str, str]], model: str | None = None
    ) -> Any: ...


class MachiRequestHandler(BaseHTTPRequestHandler):
    server_version = "MachiAI/0.2"

    @property
    def machi_server(self) -> "MachiHTTPServer":
        return self.server  # type: ignore[return-value]

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _validate_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        settings = self.machi_server.settings
        actual_host, actual_port = self.machi_server.server_address
        allowed = {
            f"http://{settings.host}:{settings.port}",
            f"http://localhost:{settings.port}",
            f"http://127.0.0.1:{actual_port}",
            f"http://localhost:{actual_port}",
        }
        if origin not in allowed:
            self._send_json(403, {"error": "Forbidden request origin"})
            return False
        return True

    def _send_static(self, path: str) -> None:
        web_root = WEB_ROOT
        requested = "index.html" if path == "/" else path.lstrip("/")
        file_path = (web_root / requested).resolve()
        if web_root.resolve() not in file_path.parents:
            self.send_error(404)
            return
        if not file_path.is_file():
            self.send_error(404)
            return
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".png": "image/png",
            ".webp": "image/webp",
            ".glb": "model/gltf-binary",
            ".gltf": "model/gltf+json",
            ".vrm": "model/gltf-binary",
        }.get(file_path.suffix.lower(), "application/octet-stream")
        body = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path.startswith("/api/") and not self._validate_origin():
            return
        if path == "/api/status":
            self._handle_status()
        elif path == "/api/conversations":
            self._send_json(200, {
                "conversations": self.machi_server.storage.list_conversations()
            })
        elif path.startswith("/api/conversations/") and path.endswith("/messages"):
            try:
                conversation_id = int(path.split("/")[-2])
                self._send_json(200, {
                    "messages": self.machi_server.storage.get_messages(conversation_id)
                })
            except (ValueError, IndexError):
                self._send_json(400, {"error": "Invalid conversation ID"})
        elif path == "/api/tasks":
            self._send_json(200, {"tasks": self.machi_server.storage.list_tasks()})
        elif path == "/api/permissions":
            self._send_json(200, {
                "permissions": self.machi_server.storage.list_permission_requests()
            })
        elif path == "/api/previews":
            self._send_json(200, {
                "previews": self.machi_server.router.website_engine.previews.list()
