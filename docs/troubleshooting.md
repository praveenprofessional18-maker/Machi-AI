# Troubleshooting

- **Missing .venv**: create it with `py -m venv .venv`.
- **Port already in use**: set `MACHI_PORT` to another port.
- **No model selected**: install a model in Ollama or set `MACHI_OLLAMA_MODEL`.
- **Slow replies time out**: raise `MACHI_INFERENCE_TIMEOUT`.