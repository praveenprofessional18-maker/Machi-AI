# Configuration

MACHI AI reads these environment variables.

| Variable | Default | Purpose |
|---|---|---|
| MACHI_DATA_DIR | ~/.machi-ai | Database, log and documents folder |
| MACHI_WORKSPACE | <data dir>/workspace | Workspace folder |
| MACHI_MODE | detected from hardware | ultra_lite, lite, standard or pro |
| MACHI_HOST | 127.0.0.1 | Server address |
| MACHI_PORT | 8001 | Server port (1-65535) |
| MACHI_OLLAMA_URL | http://127.0.0.1:11434 | Local Ollama address |
| MACHI_OLLAMA_MODEL | not set | Model name |
| MACHI_CONTEXT_LIMIT | 12 | Messages kept as context |
| MACHI_INFERENCE_TIMEOUT | 30 | Seconds to wait for the model |
| MACHI_LANGUAGE | tanglish | auto, tanglish, tamil or english |
| MACHI_STT_URL | not set | Local speech-to-text endpoint |
| MACHI_BROWSER_ALLOWLIST | empty | Comma-separated browser allowlist |

`start_machi.bat` sets its own model, context limit, timeout and port.