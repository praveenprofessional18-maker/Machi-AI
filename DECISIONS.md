# Decisions

- Use Python 3.10+, SQLite and the standard library for the core.
- Use deterministic keyword routing before local inference.
- Store all operational state in a per-user SQLite database.
- Use detected RAM-based operating modes unless `MACHI_MODE` or an explicit mode overrides
  the selection.
- Use a standard-library HTTP server and vanilla frontend to keep Milestone 2 dependency-free.
- Use Ollama's localhost API as the optional inference provider. Never auto-download models
  or install external software.
- Stream chat over Server-Sent Events and persist only completed assistant responses.
- Configure the Windows launcher for `qwen2.5:0.5b`, a 12-message context limit, and a
  60-second timeout after the user approved official Ollama installation and model download.
- Use a separate approved workspace under the MACHI data directory by default.
- Parse only explicit supported natural-language tool patterns; never execute model output
  directly or invoke a shell.
- Store permission requests and task results in SQLite so approval and task progress survive
  server restarts.
- Render website projects with deterministic standard-library templates. Invoke inference only
  for supported content customization; simple requests remain deterministic.
- Serve generated previews from a separate localhost-only static server with restrictive CSP,
  no MACHI API routes, and explicit shutdown controls.
