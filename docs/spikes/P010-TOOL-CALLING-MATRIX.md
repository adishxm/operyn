# P010 — Hosted and Local Model Tool-Calling Compatibility Spike

- **Phase:** P010 | **Date:** 2026-12-24
- **Prototype:** `src/operyn/spikes/p010_tool_calling.py`
- **Mode:** Fixture/simulation only (no API keys, no external network requests; `ollama` / live hosted providers marked `NOT_PROBED_NO_CREDENTIALS_OR_LOCAL_RUNTIME`).

| Provider Shape | Normalization | Strict Schema Check | Live API Probed |
| --- | --- | --- | --- |
| `openai_compat` | Verified (fixture) | Verified | No (no authorized key) |
| `anthropic_compat` | Verified (fixture) | Verified | No (no authorized key) |
| `gemini_compat` | Verified (fixture) | Verified | No (no authorized key) |
| `ollama_local` | Verified (fixture) | Verified | No (local model runtime not installed) |

- **Secret safety:** `redact_secrets()` scrubs API key / Bearer token patterns from diagnostic strings.
- **Rollback:** `git revert <commit>`. Zero credentials or external calls.
