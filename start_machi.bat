@echo off
setlocal
cd /d "%~dp0"
set "MACHI_OLLAMA_MODEL=qwen2.5:0.5b"
set "MACHI_CONTEXT_LIMIT=12"
set "MACHI_INFERENCE_TIMEOUT=60"
set "MACHI_PORT=8001"
if not exist ".venv\Scripts\python.exe" (
  echo Missing .venv. Create it with: py -m venv .venv
  exit /b 1
)
start "" http://127.0.0.1:8001
".venv\Scripts\python.exe" -m machi_ai.cli serve
