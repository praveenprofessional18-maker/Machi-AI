from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .hardware import OperatingMode, detect_hardware


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    workspace_path: Path
    documents_path: Path
    database_path: Path
    log_path: Path
    mode: OperatingMode
    ollama_url: str
    ollama_model: str | None
    context_limit: int
    inference_timeout: float
    language_preference: str
    host: str
    port: int
    stt_url: str | None

    @classmethod
    def load(cls, base_dir: Path | None = None, mode: OperatingMode | None = None) -> "Settings":
        env_dir = os.environ.get("MACHI_DATA_DIR")
        data_dir = base_dir or (Path(env_dir) if env_dir else Path.home() / ".machi-ai")
        data_dir.mkdir(parents=True, exist_ok=True)
        workspace_env = os.environ.get("MACHI_WORKSPACE")
        workspace_path = (
            Path(workspace_env).resolve()
            if workspace_env
            else data_dir / "workspace"
        )
        documents_path = data_dir / "documents"
        env_mode = os.environ.get("MACHI_MODE")
        selected_mode = mode or (
            OperatingMode.from_name(env_mode)
            if env_mode
            else detect_hardware(data_dir).mode
        )
        context_limit = int(os.environ.get("MACHI_CONTEXT_LIMIT", "12"))
        inference_timeout = float(os.environ.get("MACHI_INFERENCE_TIMEOUT", "30"))
        port = int(os.environ.get("MACHI_PORT", "8001"))
        if context_limit < 1:
            raise ValueError("MACHI_CONTEXT_LIMIT must be positive")
        if inference_timeout <= 0:
            raise ValueError("MACHI_INFERENCE_TIMEOUT must be positive")
        language_preference = os.environ.get("MACHI_LANGUAGE", "tanglish").lower()
        if language_preference not in {"auto", "tanglish", "tamil", "english"}:
            raise ValueError("MACHI_LANGUAGE must be auto, tanglish, tamil, or english")
        if not 1 <= port <= 65535:
            raise ValueError("MACHI_PORT must be between 1 and 65535")
        return cls(
            data_dir=data_dir,
            workspace_path=workspace_path,
            documents_path=documents_path,
            database_path=data_dir / "machi.db",
            log_path=data_dir / "machi.log",
            mode=selected_mode,
            ollama_url=os.environ.get("MACHI_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/"),
            ollama_model=os.environ.get("MACHI_OLLAMA_MODEL") or None,
            context_limit=context_limit,
            inference_timeout=inference_timeout,
            language_preference=language_preference,
            host=os.environ.get("MACHI_HOST", "127.0.0.1"),
            port=port,
            stt_url=os.environ.get("MACHI_STT_URL") or None,
        )

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
