from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .tools import ToolError, ToolResult, WorkspaceBoundary


ALLOWED_EXTENSIONS = {".txt", ".csv", ".json", ".md", ".pdf", ".docx"}


@dataclass(frozen=True)
class DocumentAnalysis:
    filename: str
    extension: str
    size_bytes: int
    text: str
    summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "extension": self.extension,
            "size_bytes": self.size_bytes,
            "text": self.text,
            "summary": self.summary,
        }


class DocumentEngine:
    def __init__(self, documents_dir: Path, max_bytes: int = 1_000_000) -> None:
        self.boundary = WorkspaceBoundary(documents_dir)
        self.max_bytes = max_bytes

    def list_documents(self) -> list[dict[str, Any]]:
        result = []
        for target in sorted(self.boundary.workspace.iterdir(), key=lambda item: item.name.lower()):
            if target.is_file() and target.suffix.lower() in ALLOWED_EXTENSIONS:
                result.append({
                    "filename": target.name,
                    "size_bytes": target.stat().st_size,
                    "extension": target.suffix.lower(),
                })
        return result

    def upload(
        self,
        filename: str,
        content: str,
        encoding: str = "utf-8",
        approved: bool = False,
    ) -> ToolResult:
        if not filename or Path(filename).name != filename:
            raise ToolError("Filename must not contain directories")
        extension = Path(filename).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            raise ToolError("Document extension is not allowed")
        target = self.boundary.resolve(filename)
        if target.exists() and not approved:
            return ToolResult(
                "approval_required",
                f"Approval required to overwrite document: {target}",
                action={"action": "upload_document", "filename": filename, "content": content,
                        "encoding": encoding},
            )
        if encoding == "base64":
            import base64

            try:
                data = base64.b64decode(content, validate=True)
            except ValueError as exc:
                raise ToolError("Document base64 is invalid") from exc
        elif encoding == "utf-8":
            data = content.encode("utf-8")
        else:
            raise ToolError("Upload encoding must be utf-8 or base64")
        if len(data) > 5_000_000:
            raise ToolError("Document exceeds the 5 MB upload limit")
        target.write_bytes(data)
        return ToolResult("completed", f"Uploaded document: {target}",
                          data={"filename": filename, "path": str(target), "size_bytes": len(data)})

    def analyse(self, filename: str) -> DocumentAnalysis:
        if not filename or Path(filename).name != filename:
            raise ToolError("Filename must not contain directories")
        target = self.boundary.resolve(filename)
        if not target.is_file():
            raise ToolError("Document does not exist")
        size = target.stat().st_size
        if size > self.max_bytes:
            raise ToolError("Document exceeds the bounded extraction limit")
        extension = target.suffix.lower()
        if extension in (".txt", ".md"):
            text = target.read_text(encoding="utf-8", errors="replace")
            summary = self._text_summary(text)
        elif extension == ".csv":
            text = target.read_text(encoding="utf-8", errors="replace")
            summary = self._csv_summary(text)
        elif extension == ".json":
            text = target.read_text(encoding="utf-8", errors="replace")
            summary = self._json_summary(text)
        elif extension == ".pdf":
            text = self._extract_pdf(target)
            summary = self._text_summary(text)
        elif extension == ".docx":
            text = self._extract_docx(target)
            summary = self._text_summary(text)
        else:
            raise ToolError("Document extension is not supported")
        return DocumentAnalysis(filename, extension, size, text[:self.max_bytes], summary)

    def generate_report(self, filename: str, approved: bool = False) -> ToolResult:
        analysis = self.analyse(filename)
        stem = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(filename).stem).strip("-") or "document"
        report_path = self.boundary.resolve(f"{stem}-report.md")
        if report_path.exists() and not approved:
            return ToolResult(
                "approval_required",
                f"Approval required to overwrite report: {report_path}",
                action={"action": "generate_document_report", "filename": filename},
            )
        report = (
            f"# Document Report: {analysis.filename}\n\n"
            f"- Type: `{analysis.extension}`\n"
            f"- Size: {analysis.size_bytes} bytes\n"
            f"- Characters: {analysis.summary.get('characters', 0)}\n"
            f"- Words: {analysis.summary.get('words', 0)}\n"
            f"- Lines: {analysis.summary.get('lines', 0)}\n\n"
            "## Summary\n\n"
            f"{analysis.summary.get('preview', 'No text preview available.')}\n\n"
            "## Findings\n\n"
            f"- {analysis.summary.get('findings', 'No findings available.')}\n"
        )
        report_path.write_text(report, encoding="utf-8")
        return ToolResult("completed", f"Generated report: {report_path}",
                          data={"report_path": str(report_path), "report": report})

    def _text_summary(self, text: str) -> dict[str, Any]:
        words = re.findall(r"\b[\w'-]+\b", text)
        preview = text[:1_000].strip()
        return {
            "characters": len(text),
            "words": len(words),
            "lines": len(text.splitlines()),
            "preview": preview,
            "findings": "Text extraction completed with bounded content.",
        }

    def _csv_summary(self, text: str) -> dict[str, Any]:
        rows = list(csv.reader(text.splitlines()))[:100]
        columns = len(rows[0]) if rows else 0
        preview = "\n".join(",".join(row) for row in rows[:10])
        return {
            "characters": len(text),
            "words": len(re.findall(r"\b[\w'-]+\b", text)),
            "lines": len(text.splitlines()),
            "rows": len(rows),
            "columns": columns,
            "preview": preview,
            "findings": f"Parsed up to 100 rows with {columns} columns.",
        }

    def _json_summary(self, text: str) -> dict[str, Any]:
        try:
            value = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ToolError(f"Invalid JSON document: {exc}") from exc
        if isinstance(value, dict):
            keys = sorted(str(key) for key in value.keys())[:100]
            preview = ", ".join(keys)
            findings = f"JSON object with {len(keys)} sample keys."
        elif isinstance(value, list):
            preview = f"{len(value)} array items"
            findings = f"JSON array with {len(value)} items."
        else:
            preview = type(value).__name__
            findings = "JSON scalar value."
        return {
            "characters": len(text),
            "words": len(re.findall(r"\b[\w'-]+\b", text)),
            "lines": len(text.splitlines()),
            "preview": preview,
            "findings": findings,
        }

    def _extract_pdf(self, target: Path) -> str:
        try:
            import pypdf
        except ImportError:
            try:
                import PyPDF2 as pypdf
            except ImportError as exc:
                raise ToolError("Optional PDF support is unavailable") from exc
        try:
            reader = pypdf.PdfReader(str(target))
            return "\n".join(page.extract_text() or "" for page in reader.pages[:100])
        except Exception as exc:
            raise ToolError(f"PDF extraction failed: {exc}") from exc

    def _extract_docx(self, target: Path) -> str:
        try:
            from docx import Document
        except ImportError as exc:
            raise ToolError("Optional DOCX support is unavailable") from exc
        try:
            document = Document(str(target))
            return "\n".join(paragraph.text for paragraph in document.paragraphs[:1000])
        except Exception as exc:
            raise ToolError(f"DOCX extraction failed: {exc}") from exc
