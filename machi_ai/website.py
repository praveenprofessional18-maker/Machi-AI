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
            return None
        if "website" not in lowered and "web site" not in lowered:
            return None
        website_type = "landing"
        for candidate in ("portfolio", "business", "dashboard", "landing"):
            if candidate in lowered:
                website_type = candidate
                break
        title_match = re.search(
            r"\b(?:called|named)\s+([A-Za-z0-9][A-Za-z0-9 _-]*?)"
            r"(?=\s+(?:with|using|in|that)|$)",
            text,
            re.I,
        )
        if title_match is None:
            title_match = re.search(
                r"\bfor\s+([A-Za-z0-9][A-Za-z0-9 _-]*?)"
                r"(?=\s+(?:with|using|in|that)|$)",
                text,
                re.I,
            )
        title = title_match.group(1).strip() if title_match else (
            "My " + website_type.title()
        )
        project_name = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or website_type
        section_match = re.search(
            r"\bsections?\s+(?:are|:)?\s*([A-Za-z0-9 ,&-]+)",
            text,
            re.I,
        )
        if section_match:
            sections = tuple(
                item.strip().title()
                for item in re.split(r"\s*,\s*|\s+and\s+", section_match.group(1))
                if item.strip()
            )
        else:
            sections = {
                "portfolio": ("About", "Projects", "Contact"),
                "business": ("Services", "About", "Contact"),
                "dashboard": ("Overview", "Activity", "Settings"),
                "landing": ("Features", "About", "Contact"),
            }[website_type]
        theme = "light" if "light theme" in lowered else "dark"
        return WebsiteSpec(website_type, title, project_name, sections, theme)

    def generate(self, spec: WebsiteSpec, approved: bool = False) -> ToolResult:
        project_path = self.boundary.resolve(spec.project_name)
        if project_path.exists() and not approved:
            return ToolResult(
                "approval_required",
                f"Approval required to overwrite existing project: {project_path}",
                action={"action": "create_website", "spec": spec.to_dict()},
            )
        project_path.mkdir(parents=True, exist_ok=True)
        html_content, css_content, js_content = self._render(spec)
        (project_path / "index.html").write_text(html_content, encoding="utf-8")
        (project_path / "styles.css").write_text(css_content, encoding="utf-8")
        (project_path / "script.js").write_text(js_content, encoding="utf-8")
        validation = self.validate(project_path)
        if validation["status"] != "valid":
            raise ToolError(f"Generated project validation failed: {validation['errors']}")
        preview = self.previews.start(project_path)
        return ToolResult(
            "completed",
            f"Created {spec.website_type} website: {project_path}",
            data={
                "project_path": str(project_path),
                "preview_url": preview["url"],
                "preview_id": preview["id"],
                "files": ["index.html", "styles.css", "script.js"],
            },
        )

    def validate(self, project_path: Path) -> dict[str, Any]:
        errors: list[str] = []
        required = ("index.html", "styles.css", "script.js")
        for name in required:
            if not (project_path / name).is_file():
                errors.append(f"Missing {name}")
        index = (project_path / "index.html").read_text(encoding="utf-8") if (
            project_path / "index.html"
        ).is_file() else ""
        for marker in ("<!doctype html>", "<html", "</html>", "<body", "</body>",
                       'href="styles.css"', 'src="script.js"'):
            if marker.lower() not in index.lower():
                errors.append(f"Missing HTML marker: {marker}")
        css = (project_path / "styles.css").read_text(encoding="utf-8") if (
            project_path / "styles.css"
        ).is_file() else ""
        if "@media" not in css:
            errors.append("Missing responsive media query")
        return {"status": "valid" if not errors else "invalid", "errors": errors}

    def _render(self, spec: WebsiteSpec) -> tuple[str, str, str]:
        safe_title = html.escape(spec.title)
        safe_type = html.escape(spec.website_type)
        sections = "".join(
            f'<section id="{re.sub(r"[^a-z0-9]+", "-", item.lower())}">'
            f"<h2>{html.escape(item)}</h2>"
            f"<p>{html.escape(spec.title)} {html.escape(item.lower())} content.</p>"
            "</section>"
            for item in spec.sections
        )
        nav = "".join(
            f'<a href="#{re.sub(r"[^a-z0-9]+", "-", item.lower())}">{html.escape(item)}</a>'
            for item in spec.sections
        )
        index = (
            "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{safe_title}</title><link rel=\"stylesheet\" href=\"styles.css\">"
            "</head><body><header><nav><strong>"
            f"{safe_title}</strong>{nav}</nav></header><main>"
            f'<section class="hero"><p>{safe_type} website</p><h1>{safe_title}</h1>'
            '<p>Created locally with MACHI AI.</p></section>'
            f"{sections}</main><footer>Local preview · MACHI AI</footer>"
            '<script src="script.js"></script></body></html>'
        )
        dark = spec.theme == "dark"
        bg = "#070b12" if dark else "#f4f7fb"
        text = "#edf6ff" if dark else "#13202e"
        panel = "#101724" if dark else "#ffffff"
        css = (
            f":root{{--bg:{bg};--text:{text};--panel:{panel};--accent:#20a9ff}}"
            "*{box-sizing:border-box}html{scroll-behavior:smooth}"
            "body{margin:0;background:var(--bg);color:var(--text);"
            "font-family:Segoe UI,sans-serif;line-height:1.6}"
            "header{position:sticky;top:0;background:var(--panel);padding:14px 6%}"
            "nav{display:flex;gap:18px;align-items:center;flex-wrap:wrap}"
            "nav strong{margin-right:auto;font-size:1.25rem}"
            "a{color:var(--accent);text-decoration:none}"
            "main{max-width:960px;margin:auto;padding:24px}"
            "section{background:var(--panel);border-radius:16px;padding:24px;margin:20px 0}"
            ".hero{min-height:55vh;display:grid;align-content:center}"
            "h1{font-size:clamp(2.5rem,8vw,6rem);margin:0}"
            "footer{text-align:center;padding:30px}"
            "@media(max-width:700px){nav{display:block}nav a{display:inline-block;"
            "margin:8px 12px 0 0}main{padding:12px}section{padding:18px}}"
        )
        js = (
            "document.querySelectorAll('a[href^=\"#\"]').forEach(function(link){"
            "link.addEventListener('click', function(){document.body.dataset.active="
            "link.getAttribute('href');});});"
        )
        return index, css, js
