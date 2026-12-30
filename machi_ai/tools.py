from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ToolError(RuntimeError):
    pass


@dataclass(frozen=True)
class ToolResult:
    status: str
    message: str
    action: dict[str, Any] | None = None
    data: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"status": self.status, "message": self.message}
        if self.action is not None:
            result["action"] = self.action
        if self.data is not None:
            result["data"] = self.data
        return result


@dataclass(frozen=True)
class CommandSpec:
    executable: str
    arguments: tuple[str, ...]


class WorkspaceBoundary:
    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)

    def resolve(self, relative_or_absolute: str) -> Path:
        if not isinstance(relative_or_absolute, str) or not relative_or_absolute.strip():
            raise ToolError("A non-empty path is required")
        raw = Path(relative_or_absolute)
        candidate = raw if raw.is_absolute() else self.workspace / raw
        resolved = candidate.resolve(strict=False)
        try:
            resolved.relative_to(self.workspace)
        except ValueError as exc:
            raise ToolError("Path escapes the approved workspace") from exc
        current = candidate
        while current != self.workspace:
            if current.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(current)):
                raise ToolError("Symlink or junction paths are not allowed")
            if current == current.parent:
                break
            current = current.parent
        return resolved


class FileTools:
    def __init__(self, workspace: Path, max_file_bytes: int = 1_000_000) -> None:
        self.boundary = WorkspaceBoundary(workspace)
        self.max_file_bytes = max_file_bytes

    def create_folder(self, path: str) -> ToolResult:
        target = self.boundary.resolve(path)
        target.mkdir(parents=True, exist_ok=True)
        return ToolResult("completed", f"Created folder: {target}", data={"path": str(target)})

    def read_file(self, path: str) -> ToolResult:
        target = self.boundary.resolve(path)
        if not target.is_file():
            raise ToolError("File does not exist")
        if target.stat().st_size > self.max_file_bytes:
            raise ToolError("File exceeds the 1 MB read limit")
        content = target.read_text(encoding="utf-8")
        return ToolResult("completed", f"Read file: {target}", data={"path": str(target), "content": content})

    def write_file(self, path: str, content: str, approved: bool = False) -> ToolResult:
        target = self.boundary.resolve(path)
        if target.exists() and not approved:
            return ToolResult(
                "approval_required",
                f"Approval required to overwrite existing file: {target}",
                action={"action": "write_file", "path": path, "content": content},
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return ToolResult("completed", f"Wrote file: {target}", data={"path": str(target)})

    def delete_file(self, path: str, approved: bool = False) -> ToolResult:
        target = self.boundary.resolve(path)
        if not target.is_file():
            raise ToolError("File does not exist")
        if not approved:
            return ToolResult(
                "approval_required",
                f"Approval required to delete file: {target}",
                action={"action": "delete_file", "path": path},
            )
        target.unlink()
        return ToolResult("completed", f"Deleted file: {target}", data={"path": str(target)})

    def list_files(self, path: str = ".") -> ToolResult:
        target = self.boundary.resolve(path)
        if not target.is_dir():
            raise ToolError("Directory does not exist")
        entries = sorted(
            [{"name": item.name, "type": "directory" if item.is_dir() else "file"} for item in target.iterdir()],
            key=lambda item: item["name"].lower(),
        )
        return ToolResult(
            "completed",
            f"Listed {len(entries)} entries: {target}",
            data={"path": str(target), "entries": entries[:500]},
        )

    def search_files(self, query: str, path: str = ".") -> ToolResult:
        if not query or "\x00" in query:
            raise ToolError("A valid search query is required")
        target = self.boundary.resolve(path)
        if not target.is_dir():
            raise ToolError("Search directory does not exist")
        matches: list[dict[str, Any]] = []
        for file_path in target.rglob("*"):
            if len(matches) >= 100:
                break
            if not file_path.is_file():
                continue
            try:
                resolved = self.boundary.resolve(str(file_path))
                if resolved.stat().st_size > self.max_file_bytes:
                    continue
                for line_number, line in enumerate(
                    resolved.read_text(encoding="utf-8", errors="replace").splitlines(), 1
                ):
                    if query.lower() in line.lower():
                        matches.append({
                            "path": str(resolved),
                            "line": line_number,
                            "text": line[:500],
                        })
                        break
            except (OSError, ToolError):
                continue
        return ToolResult(
            "completed",
            f"Found {len(matches)} files containing '{query}'",
            data={"query": query, "matches": matches},
        )
