from __future__ import annotations

import html
import re
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .tools import ToolError, ToolResult, WorkspaceBoundary


@dataclass(frozen=True)
class WebsiteSpec:
    website_type: str
    title: str
    project_name: str
    sections: tuple[str, ...]
    theme: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "website_type": self.website_type,
            "title": self.title,
            "project_name": self.project_name,
            "sections": list(self.sections),
            "theme": self.theme,
        }


class PreviewHandler(BaseHTTPRequestHandler):
    server_version = "MachiPreview/1.0"

    @property
    def preview_server(self) -> "PreviewHTTPServer":
        return self.server  # type: ignore[return-value]

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_HEAD(self) -> None:
        self._serve(send_body=False)

    def do_GET(self) -> None:
        self._serve(send_body=True)

    def _serve(self, send_body: bool) -> None:
        relative = self.path.split("?", 1)[0].split("#", 1)[0]
        relative = relative.lstrip("/")
        if not relative:
            relative = "index.html"
        target = (self.preview_server.project_root / relative).resolve(strict=False)
        try:
            target.relative_to(self.preview_server.project_root)
        except ValueError:
            self.send_error(404)
            return
        if target.is_symlink() or not target.is_file():
            self.send_error(404)
            return
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
        }.get(target.suffix.lower(), "application/octet-stream")
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'self' 'unsafe-inline'; "
                         "script-src 'self' 'unsafe-inline'; img-src 'self' data:")
        self.end_headers()
        if send_body:
            self.wfile.write(body)


class PreviewHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, project_root: Path) -> None:
        super().__init__(("127.0.0.1", 0), PreviewHandler)
        self.project_root = project_root.resolve()


class PreviewManager:
    def __init__(self) -> None:
        self._servers: dict[str, PreviewHTTPServer] = {}
        self._threads: dict[str, threading.Thread] = {}

    def start(self, project_root: Path) -> dict[str, Any]:
        project_root = project_root.resolve()
        preview_id = f"preview-{len(self._servers) + 1}"
        server = PreviewHTTPServer(project_root)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self._servers[preview_id] = server
        self._threads[preview_id] = thread
        host, port = server.server_address
        return {
            "id": preview_id,
            "url": f"http://{host}:{port}/",
            "project_path": str(project_root),
        }

    def list(self) -> list[dict[str, Any]]:
        result = []
        for preview_id, server in self._servers.items():
            host, port = server.server_address
            result.append({
                "id": preview_id,
                "url": f"http://{host}:{port}/",
                "project_path": str(server.project_root),
            })
        return result

    def stop(self, preview_id: str) -> bool:
        server = self._servers.pop(preview_id, None)
        if server is None:
            return False
        server.shutdown()
        server.server_close()
        thread = self._threads.pop(preview_id, None)
        if thread is not None:
            thread.join(timeout=2)
        return True

    def stop_all(self) -> None:
        for preview_id in list(self._servers):
            self.stop(preview_id)


class WebsiteEngine:
    def __init__(self, workspace: Path) -> None:
        self.boundary = WorkspaceBoundary(workspace)
        self.previews = PreviewManager()

    def parse_natural_language(self, request: str) -> WebsiteSpec | None:
        text = request.strip()
        lowered = text.lower()
        if not re.search(r"\b(create|build|generate|make)\b", lowered):
