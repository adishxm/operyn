"""P067 UI & cross-component E2E test harness (headless desktop fixture)."""
from __future__ import annotations

def run_ui_contract_checks(panels: list[str], required: list[str]) -> dict:
    missing = sorted(set(required) - set(panels))
    if missing:
        raise AssertionError(f"Missing required UI panels: {missing}")
    return {"status": "UI_CONTRACT_PASS", "checked_panels": len(required), "real_browser_run": False}
