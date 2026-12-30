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
                if self.machi_server.router.website_engine
                else []
            })
        elif path == "/api/browser/status":
            self._send_json(200, {
                "browser": self.machi_server.browser.detect().to_dict()
            })
        elif path == "/api/documents":
            self._send_json(200, {
                "documents": self.machi_server.documents.list_documents()
            })
        elif path == "/api/human/status":
            three_dir = WEB_ROOT / "3d"
            model_paths = tuple(
                three_dir / name
                for name in ("machi.glb", "machi.gltf", "machi.vrm")
            )
            model_path = next(
                (path for path in model_paths if path.is_file()),
                None,
            )
            self._send_json(200, {
                "stt": self.machi_server.stt.detect().to_dict(),
                "avatar": "/assets/machi-avatar.webp",
                "language": self.machi_server.settings.language_preference,
                "three": {
                    "available": model_path is not None,
                    "model": (
                        f"/3d/{model_path.name}"
                        if model_path is not None
                        else None
                    ),
                    "fallback": "2d",
                    "reason": (
                        None
                        if model_path is not None
                        else "Compatible rigged 3D model asset is not present"
                    ),
                },
            })
        elif path == "/api/memory":
            self._send_json(200, {
                "memory": self.machi_server.storage.list_memory()
            })
        elif path.startswith("/assets/"):
            self._send_static(path)
        elif path.startswith("/avatar/"):
            self._send_static(path)
        elif path.startswith("/3d/"):
            self._send_static(path)
        elif path in (
            "/",
            "/index.html",
            "/style.css",
            "/app.js",
            "/human.css",
            "/human.js",
        ):
            self._send_static(path)
        else:
            self.send_error(404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path.startswith("/api/") and not self._validate_origin():
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            limit = 5_000_000 if path in (
                "/api/documents/upload",
                "/api/assets/avatar",
            ) else 1_000_000
            if length > limit:
                raise ValueError(f"Request body exceeds {limit} bytes")
            body = json.loads(self.rfile.read(length)) if length else {}
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": f"Invalid JSON: {exc}"})
            return
        if path == "/api/conversations":
            title = body.get("title", "New conversation")
            if not isinstance(title, str):
                self._send_json(400, {"error": "title must be a string"})
                return
            conversation_id = self.machi_server.storage.create_conversation(title)
            self._send_json(201, {"conversation_id": conversation_id})
        elif path == "/api/chat":
            self._handle_chat(body)
        elif path.startswith("/api/permissions/") and path.endswith("/approve"):
            try:
                permission_id = int(path.split("/")[-2])
                result = self.machi_server.router.approve_permission(permission_id)
                permission = self.machi_server.storage.get_permission_request(permission_id)
                if permission and permission["conversation_id"]:
                    self.machi_server.storage.add_message(
                        permission["conversation_id"], "assistant", result.message
                    )
                self.machi_server.storage.record_audit("permission.approved", {
                    "permission_id": permission_id,
                    "status": result.status,
                })
                self._send_json(200, result.to_dict())
            except (ValueError, IndexError):
                self._send_json(400, {"error": "Invalid permission ID"})
            except ToolError as exc:
                self._send_json(409, {"error": str(exc)})
        elif path.startswith("/api/previews/") and path.endswith("/stop"):
            try:
                preview_id = path.split("/")[-2]
                website_engine = self.machi_server.router.website_engine
                if website_engine is None or not website_engine.previews.stop(preview_id):
                    self._send_json(404, {"error": "Preview does not exist"})
                else:
                    self._send_json(200, {"status": "stopped", "preview_id": preview_id})
            except (ValueError, IndexError):
                self._send_json(400, {"error": "Invalid preview ID"})
        elif path == "/api/browser/analyse":
            self._handle_browser_analyse(body)
        elif path == "/api/documents/upload":
            self._handle_document_upload(body)
        elif path == "/api/documents/analyse":
            self._handle_document_analyse(body)
        elif path == "/api/documents/report":
            self._handle_document_report(body)
        elif path == "/api/human/transcribe":
            self._handle_human_transcribe(body)
        elif path == "/api/assets/avatar":
            self._handle_avatar_upload(body)
        elif path == "/api/memory":
            key = body.get("key")
            value = body.get("value")
            if not isinstance(key, str) or not key.strip() or value is None:
                self._send_json(400, {"error": "key and value are required"})
                return
            self.machi_server.storage.set_memory(key.strip(), value)
            self.machi_server.storage.record_audit("memory.updated", {"key": key.strip()})
            self._send_json(200, {"status": "completed", "key": key.strip(), "value": value})
        else:
            self.send_error(404)
