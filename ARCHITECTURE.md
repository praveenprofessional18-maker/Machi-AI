# Architecture

The current core is a dependency-free Python package. Configuration selects a data directory
and operating mode. Hardware detection probes CPU, RAM and disk. SQLite stores tasks, audit
events, memory and agent runs. A deterministic task router executes three core agents:
intent classification, task planning and capability checking.

Configuration uses an explicit `MACHI_MODE` or detected RAM-based mode when no override is
provided. The core remains dependency-free; pytest is used only for development validation.

Milestone 2 adds a standard-library localhost HTTP server, vanilla static interface, SQLite
conversation tables, and an Ollama API adapter. Chat streams Server-Sent Events. Ollama
discovery is read-only; model download and external software installation are never automatic.

Milestone 3 adds a native `ToolEngine`, canonical `WorkspaceBoundary`, typed `CommandExecutor`,
and SQLite permission requests. Supported natural-language tool requests are parsed
deterministically by `TaskRouter` before inference. Commands use `subprocess` with
`shell=False`, exact allowlist specifications, workspace cwd, timeout, and output limits.

Milestone 4 adds a deterministic `WebsiteEngine` and isolated `PreviewManager`. Website
requests are parsed before inference, rendered from reusable templates, validated, and
served by a separate localhost-only static server. Preview servers expose only their project
root, use restrictive CSP headers, and have explicit shutdown controls.

Milestone 5 adds lazy optional `BrowserAutomation`, bounded `DocumentEngine`, and
`LocalSTTProvider`. Browser automation imports Playwright only when required and reports
unavailable status when absent. Documents are restricted to an approved documents directory,
with 5 MB upload and 1 MB extraction limits. API requests validate localhost Origin headers.
Human Mode loads its CSS/JS only on activation and uses the existing chat endpoint, the
supplied portrait asset, browser synthetic speech, and an optional configured local STT URL.

Today's UI upgrade keeps all voice processing in the browser and existing local services.
Voice Studio settings persist in `localStorage`; voices are enumerated from installed
Windows/Web Speech voices. Speech output uses genuine `SpeechSynthesisUtterance`
parameters. Microphone recording uses the existing optional local STT endpoint and bounded
MediaRecorder audio. Human Mode stops capture before playback to reduce self-capture.
The Living Avatar button and AI core are CSS/DOM-only animations, with the core state
driven by real chat status. The pose-sheet avatar remains the only implemented character.

The Digital Brain adds a dependency-free central orchestrator for understanding,
language and complexity analysis, relevant SQLite memory retrieval, bounded planning,
and general chat routing. It does not create additional model instances. The Ollama
provider remains the sole language generation engine. Exact previous-question context
is retrieved from SQLite and returned without model interpretation. Memory entries are
stored knowledge, not model weights or claims of retraining.
