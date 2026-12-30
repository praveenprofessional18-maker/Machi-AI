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

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        if path.startswith("/api/memory/") and not self._validate_origin():
            return
        if path.startswith("/api/memory/"):
            key = path.rsplit("/", 1)[-1]
            from urllib.parse import unquote

            key = unquote(key)
            deleted = self.machi_server.storage.delete_memory(key)
            if deleted:
                self.machi_server.storage.record_audit("memory.deleted", {"key": key})
                self._send_json(200, {"status": "completed", "key": key})
            else:
                self._send_json(404, {"error": "Memory key does not exist"})
            return
        self.send_error(404)

    def _handle_status(self) -> None:
        settings = self.machi_server.settings
        hardware = detect_hardware(settings.data_dir)
        usage = detect_resource_usage(settings.data_dir)
        inference = self.machi_server.provider.detect()
        self._send_json(200, {
            "hardware": hardware.to_dict(),
            "usage": usage,
            "inference": inference.to_dict(),
            "agents": {
                "available": 3,
                "profiles": [
                    "core.intent_classifier",
                    "core.task_planner",
                    "core.capability_check",
                ],
            },
            "counts": self.machi_server.storage.get_status_counts(),
            "language": self.machi_server.settings.language_preference,
        })

    def _handle_browser_analyse(self, body: dict[str, Any]) -> None:
        url = body.get("url")
        approved = body.get("approved", False)
        if not isinstance(url, str) or not isinstance(approved, bool):
            self._send_json(400, {"error": "url and approved are required"})
            return
        try:
            result = self.machi_server.browser.analyse(url, approved)
            self._send_json(200, result.to_dict())
        except ToolError as exc:
            self._send_json(400, {"error": str(exc)})

    def _handle_document_upload(self, body: dict[str, Any]) -> None:
        filename = body.get("filename")
        content = body.get("content")
        encoding = body.get("encoding", "utf-8")
        approved = body.get("approved", False)
        if (
            not isinstance(filename, str)
            or not isinstance(content, str)
            or not isinstance(encoding, str)
            or not isinstance(approved, bool)
        ):
            self._send_json(400, {"error": "filename, content, encoding and approved are required"})
            return
        try:
            result = self.machi_server.documents.upload(
                filename, content, encoding, approved
            )
            self._send_json(201 if result.status == "completed" else 202, result.to_dict())
        except ToolError as exc:
            self._send_json(400, {"error": str(exc)})

    def _handle_document_analyse(self, body: dict[str, Any]) -> None:
        filename = body.get("filename")
        if not isinstance(filename, str):
            self._send_json(400, {"error": "filename is required"})
            return
        try:
            self._send_json(200, self.machi_server.documents.analyse(filename).to_dict())
        except ToolError as exc:
            self._send_json(400, {"error": str(exc)})

    def _handle_document_report(self, body: dict[str, Any]) -> None:
        filename = body.get("filename")
        approved = body.get("approved", False)
        if not isinstance(filename, str) or not isinstance(approved, bool):
            self._send_json(400, {"error": "filename and approved are required"})
            return
        try:
            result = self.machi_server.documents.generate_report(filename, approved)
            self._send_json(201 if result.status == "completed" else 202, result.to_dict())
        except ToolError as exc:
            self._send_json(400, {"error": str(exc)})

    def _handle_human_transcribe(self, body: dict[str, Any]) -> None:
        audio = body.get("audio_base64")
        language = body.get("language", "en-US")
        if not isinstance(audio, str) or not isinstance(language, str):
            self._send_json(400, {"error": "audio_base64 and language are required"})
            return
        try:
            text = self.machi_server.stt.transcribe(audio, language)
            self._send_json(200, {"text": text})
        except RuntimeError as exc:
            self._send_json(503, {"error": str(exc)})

    def _handle_avatar_upload(self, body: dict[str, Any]) -> None:
        data_url = body.get("data_url")
        if not isinstance(data_url, str) or not data_url.startswith(
            "data:image/webp;base64,"
        ):
            self._send_json(400, {"error": "A WebP data URL is required"})
            return
        try:
            data = base64.b64decode(data_url.split(",", 1)[1], validate=True)
        except (ValueError, binascii.Error):
            self._send_json(400, {"error": "Invalid WebP data"})
            return
        if len(data) > 2_000_000 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
            self._send_json(400, {"error": "Invalid or oversized WebP data"})
            return
        asset = AVATAR_PATH
        asset.parent.mkdir(parents=True, exist_ok=True)
        asset.write_bytes(data)
        self._send_json(200, {"status": "completed", "path": str(asset)})

    def _handle_chat(self, body: dict[str, Any]) -> None:
        conversation_id = body.get("conversation_id")
        message = body.get("message")
        model = body.get("model")
        language = body.get("language", self.machi_server.settings.language_preference)
        if not isinstance(conversation_id, int):
            self._send_json(400, {"error": "conversation_id must be an integer"})
            return
        if not isinstance(message, str) or not message.strip():
            self._send_json(400, {"error": "message must be a non-empty string"})
            return
        if model is not None and not isinstance(model, str):
            self._send_json(400, {"error": "model must be a string"})
            return
        if not isinstance(language, str):
            self._send_json(400, {"error": "language must be a string"})
            return
        try:
            storage = self.machi_server.storage
            storage.add_message(conversation_id, "user", message.strip())
            self._record_memory_from_message(conversation_id, message.strip())
            if storage.get_conversation_title(conversation_id) == "New conversation":
                storage.update_conversation_title(conversation_id, message.strip())
            storage.record_audit("chat.request", {
                "conversation_id": conversation_id,
                "language": language,
                "model": model,
            })
            brain = DigitalBrain()
            analysis = brain.understand(message.strip(), language)
            plan = brain.plan(analysis, message.strip())
            storage.record_audit("brain.understood", {
                "conversation_id": conversation_id,
                "intent": analysis.intent,
                "language": analysis.language,
                "complexity": analysis.complexity,
                "plan": plan,
            })
            previous_question_request = bool(re.search(
                r"\b(previous|prior|earlier|last)\b.*\b(question|asked|message)\b"
                r"|what did i ask",
                message.strip().lower(),
            ))
            if previous_question_request:
                previous = storage.get_previous_user_message(conversation_id)
                if previous:
                    result = ToolResult(
                        "completed",
                        f"Your previous question was: {previous}",
                        data={"previous_question": previous},
                    )
                else:
                    result = ToolResult(
                        "completed",
                        "I could not find an earlier user question in this conversation.",
                    )
                self._send_tool_stream(storage, conversation_id, result)
                return
            website_result = self.machi_server.router.execute_website_request(
                message.strip(), conversation_id
            )
            if website_result is not None:
                self._send_tool_stream(storage, conversation_id, website_result)
                return
            tool_result = self.machi_server.router.execute_tool_request(
                message.strip(), conversation_id
            )
            if tool_result is not None:
                self._send_tool_stream(storage, conversation_id, tool_result)
                return
            self.machi_server.router.route(message.strip())
            history = storage.get_messages(conversation_id, self.machi_server.settings.context_limit)
            provider_messages = [
                {"role": item["role"], "content": item["content"]}
                for item in history
                if item["role"] in ("user", "assistant")
            ]
            language_value = {
                "en-US": "english",
                "en-IN": "tanglish",
                "ta-IN": "tamil",
            }.get(language.lower(), language.lower())
            language_instruction = {
                "english": "Respond in English.",
                "tamil": "Respond in Tamil.",
                "tanglish": "Respond in natural Tanglish (Tamil words written in Latin letters).",
                "auto": "Match the user's language; ask for clarification if uncertain.",
            }.get(language_value, "Ask for clarification about the requested language.")
            all_memory = storage.list_memory()
            memory_entries = brain.relevant_memory(message.strip(), all_memory)
            memory_text = "\n".join(
                f"- {item['key']}: {item['value']}"
                for item in memory_entries[:20]
            )
            memory_instruction = (
                f"\nPermanent user memory:\n{memory_text}"
                if memory_text else ""
            )
            analysis_instruction = (
                f"\nTask analysis: intent={analysis.intent}; "
                f"language={analysis.language}; complexity={analysis.complexity}; "
                f"plan={' -> '.join(plan)}."
                "\nKeep the answer concise, relevant, and non-repetitive."
            )
            provider_messages.insert(0, {
                "role": "system",
                "content": (
                    f"{MACHI_SYSTEM_PROMPT}\nLanguage preference: {language_instruction}"
                    f"{memory_instruction}{analysis_instruction}"
                ),
            })
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            chunks: list[str] = []
            try:
                for chunk in self.machi_server.provider.stream_chat(provider_messages, model):
                    chunks.append(chunk)
                    self.wfile.write(
                        f"data: {json.dumps({'content': chunk})}\n\n".encode("utf-8")
                    )
                    self.wfile.flush()
                full_response = "".join(chunks)
                if not full_response:
                    raise InferenceError("Ollama returned an empty response")
                storage.add_message(conversation_id, "assistant", full_response)
                storage.record_audit("chat.completed", {
                    "conversation_id": conversation_id,
                    "response_chars": len(full_response),
                })
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
            except (InferenceError, OSError) as exc:
                storage.record_audit("chat.failed", {
                    "conversation_id": conversation_id,
                    "error": str(exc),
                })
                self.wfile.write(
                    f"data: {json.dumps({'error': str(exc)})}\n\n".encode("utf-8")
                )
                self.wfile.flush()
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})

    def _send_tool_stream(
        self,
        storage: TaskStorage,
        conversation_id: int,
        result: Any,
    ) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        status_payload = {
            "status": result.status,
            "message": result.message,
        }
        if result.data:
            status_payload["data"] = result.data
        self.wfile.write(f"data: {json.dumps(status_payload)}\n\n".encode("utf-8"))
        if result.status == "completed":
            storage.add_message(conversation_id, "assistant", result.message)
        storage.record_audit("tool.executed", {
            "conversation_id": conversation_id,
            "status": result.status,
            "action": result.action,
        })
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()

    def _record_memory_from_message(self, conversation_id: int, message: str) -> None:
        import re

        storage = self.machi_server.storage
        correction = re.match(
            r"(?i)^correct\s+(?:my\s+)?([a-z][a-z0-9_-]*)\s+(?:to|as)\s+(.+)$",
            message,
        )
        forget = re.match(r"(?i)^forget\s+(?:memory\s+)?([a-z][a-z0-9_-]*)$", message)
        if correction:
            key = correction.group(1).strip().lower()
            value = correction.group(2).strip().rstrip(".")
            if value:
                storage.set_memory(key, value)
                storage.record_audit("memory.corrected", {
                    "conversation_id": conversation_id,
                    "key": key,
                })
            return
        if forget:
            key = forget.group(1).strip().lower()
            if storage.delete_memory(key):
                storage.record_audit("memory.deleted", {
                    "conversation_id": conversation_id,
                    "key": key,
                })
            return
        patterns = (
            (r"(?i)^remember(?:\s+that)?\s+(.+)$", "remembered"),
            (r"(?i)^my name is\s+(.+)$", "preferred_name"),
            (r"(?i)^i prefer\s+(.+)$", "preference"),
        )
        for pattern, key in patterns:
            match = re.match(pattern, message)
            if match:
                value = match.group(1).strip().rstrip(".")
                if value:
                    storage.set_memory(key, value)
                    storage.record_audit("memory.updated", {
                        "conversation_id": conversation_id,
                        "key": key,
                    })
                break


class MachiHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        address: tuple[str, int],
        settings: Settings,
        storage: TaskStorage,
        provider: ChatProvider,
        router: TaskRouter,
        browser: BrowserAutomation,
        documents: DocumentEngine,
        stt: LocalSTTProvider,
    ) -> None:
        self.settings = settings
        self.storage = storage
        self.provider = provider
        self.router = router
        self.browser = browser
        self.documents = documents
        self.stt = stt
        super().__init__(address, MachiRequestHandler)

    def server_close(self) -> None:
        router = getattr(self, "router", None)
        if router is not None and router.website_engine is not None:
            router.website_engine.previews.stop_all()
        super().server_close()


def create_server(
    settings: Settings,
    storage: TaskStorage,
    provider: ChatProvider | None = None,
) -> MachiHTTPServer:
    selected_provider = provider or OllamaProvider(
        settings.ollama_url,
        settings.inference_timeout,
        settings.context_limit,
        settings.ollama_model,
    )
    website_engine = WebsiteEngine(settings.workspace_path)
    browser = BrowserAutomation(settings.workspace_path)
    documents = DocumentEngine(settings.documents_path)
    stt = LocalSTTProvider(settings.stt_url, settings.inference_timeout)
    router = TaskRouter(
        storage,
        ToolEngine(settings.workspace_path),
        website_engine,
    )
    return MachiHTTPServer(
        (settings.host, settings.port),
        settings,
        storage,
        selected_provider,
        router,
        browser,
        documents,
        stt,
    )
