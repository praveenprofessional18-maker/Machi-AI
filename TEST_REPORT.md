# Test Report

## Today's voice and interface upgrades - Verified

- Command: `python -m pytest -q`
- Final result: 30 passed, 1 skipped in 10.66 seconds.
- JavaScript syntax: `app.js`, `human.js`, and `avatar.js` passed `node --check`.
- Live server: `http://127.0.0.1:8001/` returned HTTP 200.
- Living Avatar button: verified in live browser with the existing pose-sheet character,
  cyan frame, tooltip, and Human Mode transition.
- Central AI Core: live M-core and idle state verified; chat responses reached real Ollama
  and returned `CORE OK`.
- Voice Studio: live browser listed five installed voices, including Microsoft George,
  Hazel, Susan, Heera, and Ravi. Friendly preset, pitch 1.05, speed 1.10, and volume
  85% were saved and recovered after page reload.
- Voice preview: real browser speech synthesis started and returned avatar state from
  `SPEAKING` to `IDLE`.
- Microphone: MIC was verified to display unavailable-local-STT text fallback because no
  local STT endpoint is configured. Echo cancellation, noise suppression, and
  auto gain control are enabled when a local STT endpoint is configured.
- Browser console: no new application console error was observed during the live UI checks.
- Resource sample: available RAM 0.53 GB; MACHI server working set 28.32 MB; Ollama
  working set 17.72 MB; launcher process 3.63 MB.
- Unresolved: local offline STT, Microsoft Valluvar if not installed, true phoneme lip-sync,
  and hardware-audible playback measurement.

## Repository regression audit - Verified

- Command: `python -m pytest -rs`
- Final result: 28 passed, 1 skipped in 11.61 seconds.
- Test inventory: 29 node IDs collected; 28 passing and 1 expected skip is the correct
  result shape. The earlier `29 passed, 1 skipped` report incorrectly counted the skipped
  node ID as passed.
- Port audit: `start_machi.bat` uses 8001, while the Python default previously used 8000.
  The Python default is now aligned to 8001; direct `MACHI_PORT` overrides remain supported.
- Avatar audit: the animated 3x3 pose-sheet avatar remains integrated and replaces the static
  portrait in Human Mode. `/assets/machi-avatar.webp` remains a fallback/upload asset.
- Unit avatar verification: 8 states passed in the standalone mock-DOM verifier.
- Live browser: Human Mode loaded the animated character; idle, listening, thinking,
  speaking, greeting, happy, explaining, and error states changed actual state/frame labels.
- Real voice playback integration: browser `speechSynthesis` was available with 5 voices,
  an actual Human Mode response entered `SPEAKING`, and subtitles displayed the response.
  Audible hardware playback was not directly measured.
- Local STT: unavailable; no STT endpoint is configured, but text fallback is operational.
- Conversation memory: two live turns recalled `Audit User`; SQLite stored
  `user,assistant,user,assistant`.
- Restart persistence: conversation 43 remained with both messages after server restart.
- Memory optimization: after a model unload request, available RAM rose from 0.58 GB to
  1.02 GB in the current measurement. MACHI server working set was 22.56 MB plus a
  2.89 MB launcher process; Ollama working set was 26.52 MB.
- Browser process overhead: no browser processes are owned or measured as MACHI resources;
  integrated browser sessions remain outside this audit and can consume substantial RAM.
- Live server: `http://127.0.0.1:8001/` returned HTTP 200.

## Chat and language repair - Verified

- Command: `python -m pytest -q`
- Result: 22 passed, 1 skipped.
- Live localhost: restarted successfully and `/` returned HTTP 200.
- Normal chat browser test with the local `qwen2.5:0.5b` model:
  - `hi` -> `Vanakkam! Naan nalla irukken. Nee enna pannura?`
  - `ena ahh pannara` -> `Naan nalla irukken. Nee enna pannura?`
  - `epadi irukka` -> `Naan nalla irukken. Nee eppadi irukka?`
  - `un peyar enna` -> `En peyar MACHI AI.`
  - `create a portfolio website` -> approval-required tool result for the existing
    `my-portfolio` project.
- Human Mode browser test:
  - The same four Tanglish messages produced the same completed subtitles.
  - `create a portfolio website` surfaced the approval-required tool result.
- SSE browser check: partial chunks, JSON content, completed tool results, `[DONE]`,
  and an actual Ollama error event were parsed correctly.
- Actual error event: `Ollama HTTP 404: Not Found` for a missing model.
- No larger model was downloaded.

## Human Mode repair - Verified

- Command: `python -m pytest -q`
- Result: 22 passed, 1 skipped.
- Live localhost: `/` and `/assets/machi-avatar.webp` returned HTTP 200.
- Avatar response: `Content-Type: image/webp`, 69,268 bytes.
- Browser: a 375 x 667 viewport rendered the supplied portrait at 768 x 1024,
  had 375 px document scroll width, and kept MIC, MUTE, STOP, and text input within
  the visible viewport.
- Failure fallback: aborting the avatar request showed the local upload option and
  hid the eye and mouth overlays.

## Milestone 1 - Verified

- Command: `python -m pytest`
- Result: 5 passed in 0.22 seconds.
- CLI hardware inspect: Windows 11, AMD64, 12 CPUs, 8,297,689,088 RAM bytes,
  49,398,272,000 free disk bytes, Standard mode.
- CLI route: `list files` classified as `inspect`, planned three steps, selected
  `filesystem_read`, and persisted one task plus three agent runs.
- CLI startup measurement: 259 ms on the current Windows host.
- SQLite database size after the check: 28,672 bytes.

## Milestone 2 - Verified

- Command: `python -m pytest`
- Result: 8 passed, 1 skipped in 3.32 seconds.
- Web endpoint tests: static page, status, conversation creation, streaming chat,
  bounded context, and SQLite persistence passed.
- Live localhost verification: `/` returned HTTP 200 and `/api/status` returned real
  Windows hardware, RAM usage, 3 agent profiles, and SQLite counts.
- Live chat verification: the server returned a clear SSE error when no Ollama model was
  available.
- Ollama detection: executable absent, API unavailable, no models detected.
- Live inference test skipped because Ollama/model availability was absent.
- Current host status: 8.297 GB RAM, 12 CPUs, 90.98% RAM used at measurement time.

## Milestone 2 - Completion Check
