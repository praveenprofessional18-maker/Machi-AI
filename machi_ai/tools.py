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


class CommandExecutor:
    def __init__(self, workspace: Path, timeout: float = 30.0, output_limit: int = 65_536) -> None:
        self.workspace = workspace.resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        self.output_limit = output_limit
        self.specs = {
            "python": CommandSpec(sys.executable, ("--version",)),
            "python_pytest": CommandSpec(sys.executable, ("-m", "pytest")),
            "python_compile": CommandSpec(sys.executable, ("-m", "compileall", "-q", ".")),
            "git_status": CommandSpec(shutil.which("git") or "", ("status", "--short")),
            "git_diff_stat": CommandSpec(shutil.which("git") or "", ("diff", "--stat")),
        }

    def execute(self, command: str, arguments: tuple[str, ...] = ()) -> ToolResult:
        spec = self.specs.get(command)
        if spec is None:
            raise ToolError("Command is not allowlisted")
        if not spec.executable:
            raise ToolError("Required executable is unavailable")
        if arguments:
            raise ToolError("This command does not accept arguments")
        command_line = [spec.executable, *spec.arguments]
        try:
            completed = subprocess.run(
                command_line,
                cwd=self.workspace,
                shell=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ToolError(f"Command timed out after {self.timeout} seconds") from exc
        except OSError as exc:
            raise ToolError(f"Command could not start: {exc}") from exc
        output = (completed.stdout + completed.stderr)[: self.output_limit]
        truncated = len(completed.stdout + completed.stderr) > self.output_limit
        return ToolResult(
            "completed" if completed.returncode == 0 else "failed",
            f"Command exited with code {completed.returncode}",
            data={
                "command": command,
                "exit_code": completed.returncode,
                "output": output,
                "truncated": truncated,
            },
        )


class ToolEngine:
    def __init__(self, workspace: Path) -> None:
        self.files = FileTools(workspace)
        self.commands = CommandExecutor(workspace)

    def execute(self, action: dict[str, Any], approved: bool = False) -> ToolResult:
        name = action.get("action")
        if not isinstance(name, str):
            raise ToolError("A typed action is required")
        try:
            if name == "create_folder":
                return self.files.create_folder(str(action.get("path", "")))
            if name == "read_file":
                return self.files.read_file(str(action.get("path", "")))
            if name == "write_file":
                content = action.get("content")
                if not isinstance(content, str):
                    raise ToolError("write_file content must be a string")
                return self.files.write_file(str(action.get("path", "")), content, approved)
            if name == "delete_file":
                return self.files.delete_file(str(action.get("path", "")), approved)
            if name == "list_files":
                return self.files.list_files(str(action.get("path", ".")))
            if name == "search_files":
                query = action.get("query")
                if not isinstance(query, str):
                    raise ToolError("search_files query must be a string")
                return self.files.search_files(query, str(action.get("path", ".")))
            if name == "run_command":
                command = action.get("command")
                arguments = action.get("arguments", ())
                if not isinstance(command, str) or not isinstance(arguments, (list, tuple)):
                    raise ToolError("run_command requires a command and typed arguments")
                if any(not isinstance(item, str) for item in arguments):
                    raise ToolError("Command arguments must be strings")
                return self.commands.execute(command, tuple(arguments))
            raise ToolError("Action is not supported")
        except OSError as exc:
            raise ToolError(f"Filesystem operation failed: {exc}") from exc

    def parse_natural_language(self, request: str) -> dict[str, Any] | None:
        text = request.strip()
        lowered = text.lower()
        if lowered == "run tests" or lowered == "run project tests":
            return {"action": "run_command", "command": "python_pytest", "arguments": []}
        if lowered == "check python version":
            return {"action": "run_command", "command": "python", "arguments": []}
        if lowered == "show git status":
            return {"action": "run_command", "command": "git_status", "arguments": []}
        if lowered == "compile python project":
            return {"action": "run_command", "command": "python_compile", "arguments": []}
        if lowered == "show git diff stat":
            return {"action": "run_command", "command": "git_diff_stat", "arguments": []}
        match = re.match(r"^create (?:project )?folder\s+(.+)$", text, re.I)
        if match:
            return {"action": "create_folder", "path": match.group(1).strip()}
        match = re.match(r"^create file\s+(.+?)\s+with content\s+([\s\S]*)$", text, re.I)
        if match:
            return {"action": "write_file", "path": match.group(1).strip(), "content": match.group(2)}
        match = re.match(r"^edit file\s+(.+?)\s+with content\s+([\s\S]*)$", text, re.I)
        if match:
            return {"action": "write_file", "path": match.group(1).strip(), "content": match.group(2)}
        match = re.match(r"^read file\s+(.+)$", text, re.I)
        if match:
            return {"action": "read_file", "path": match.group(1).strip()}
        match = re.match(r"^delete file\s+(.+)$", text, re.I)
        if match:
            return {"action": "delete_file", "path": match.group(1).strip()}
        match = re.match(r"^list files(?:\s+in\s+(.+))?$", text, re.I)
        if match:
            return {"action": "list_files", "path": match.group(1) or "."}
        match = re.match(r"^search files for\s+(.+?)(?:\s+in\s+(.+))?$", text, re.I)
        if match:
            return {"action": "search_files", "query": match.group(1).strip(), "path": match.group(2) or "."}
        return None
