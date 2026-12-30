# MACHI AI

MACHI AI is an offline-first personal AI assistant under active development.

## Milestone 1

```powershell
python -m machi_ai.cli inspect
python -m machi_ai.cli route "list files"
python -m pytest
```

## Milestone 2 - localhost

Windows:

```powershell
.\start_machi.bat
```

The Windows launcher starts MACHI AI on `http://127.0.0.1:8001` to avoid the common
port 8000 conflict on shared Windows hosts.

The Windows launcher selects `qwen2.5:0.5b`, a 12-message context limit, and a 60-second
inference timeout. Change `MACHI_OLLAMA_MODEL` in `start_machi.bat` only when another model
is already installed.

Linux:

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e .
python -m machi_ai.cli serve
```

Open http://127.0.0.1:8001 via `start_machi.bat`. Direct CLI startup also defaults to
port 8001. MACHI AI detects a local Ollama installation and models.
No model or software is downloaded automatically. Set `MACHI_OLLAMA_MODEL` to select a
model. Optional environment variables: `MACHI_CONTEXT_LIMIT`, `MACHI_INFERENCE_TIMEOUT`,
`MACHI_OLLAMA_URL`, `MACHI_HOST`, and `MACHI_PORT`.

## Milestone 3 - approved workspace tools

The default approved workspace is `%USERPROFILE%\.machi-ai\workspace` on Windows.
Set `MACHI_WORKSPACE` to change it. Supported deterministic chat commands include:

- `create folder <path>`
- `create file <path> with content <text>`
- `edit file <path> with content <text>`
- `read file <path>`
- `list files in <path>`
- `search files for <query> in <path>`
- `run tests`
- `check python version`
- `show git status`

Existing-file edits require explicit approval in the localhost interface.

## Milestone 4 - website generation

Supported deterministic chat requests include:

- `create a portfolio website called <title>`
- `create a business website called <title>`
- `create a landing website called <title>`
- `create a dashboard website called <title>`

Generated projects contain `index.html`, `styles.css`, and `script.js` in the approved
workspace. A separate localhost preview server is started for each project. Preview
servers expose static project files only and can be stopped from the interface.
