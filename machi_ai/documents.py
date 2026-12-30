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
