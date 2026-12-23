# P010 — Hosted and Local Model Tool-Calling Compatibility Spike | Attempt `20261223T203930102925Z`

- **Automated outcome:** `TEST_PASS` (fixture/simulation only; no live API keys or external network calls)
- **Deliverables:** `src/operyn/spikes/p010_tool_calling.py`, `docs/spikes/P010-TOOL-CALLING-MATRIX.md`, `tests/phases/P010/test_p010_tool_calling.py`.
- **Verification:** `2/2` test groups passing (`4` provider subtests: `openai_compat`, `anthropic_compat`, `gemini_compat`, `ollama_local`), rejects unsupported provider/tool/arg types/extra args, verifies key redaction.
- **Limitation:** Live hosted APIs and local Ollama runtime not probed (no credentials/runtime installed).
- **Rollback:** `git revert <commit>`.
