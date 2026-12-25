#!/usr/bin/env python3
"""Operyn Elite native Windows desktop shell (zero-dependency tkinter + typed IPC).

Run interactively: python src/operyn/desktop/shell.py
Run headless lifecycle smoke: python src/operyn/desktop/shell.py --smoke-test
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field


@dataclass
class DesktopAppState:
    title: str = "Operyn Elite"
    active_panel: str = "chat"
    workspace_root: str = "."
    status: str = "STOPPED"
    launch_count: int = 0
    requires_external_web_service: bool = False
    open_events: list[str] = field(default_factory=list)

    def launch(self) -> None:
        if self.status == "RUNNING":
            raise RuntimeError("Shell already running")
        self.status = "RUNNING"
        self.launch_count += 1
        self.open_events.append(f"LAUNCH#{self.launch_count}")

    def close(self) -> None:
        if self.status != "RUNNING":
            raise RuntimeError("Shell is not running")
        self.status = "STOPPED"
        self.open_events.append(f"CLOSE#{self.launch_count}")

    def relaunch(self) -> None:
        if self.status == "RUNNING":
            self.close()
        self.launch()

    def snapshot(self) -> dict:
        return {
            "title": self.title,
            "active_panel": self.active_panel,
            "status": self.status,
            "launch_count": self.launch_count,
            "requires_external_web_service": self.requires_external_web_service,
            "events": list(self.open_events),
        }


def run_interactive(state: DesktopAppState) -> int:
    """Launch the real integrated Operyn Elite native desktop workbench (UI v4)."""
    import pathlib

    src_dir = str(pathlib.Path(__file__).resolve().parents[2])
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)

    from operyn.desktop.web_bridge import launch_native_desktop_ui

    state.launch()

    def _on_close() -> None:
        if state.status == "RUNNING":
            state.close()

    return launch_native_desktop_ui(on_close_callback=_on_close)


def run_smoke_test() -> dict:
    state = DesktopAppState()
    state.launch()
    state.close()
    state.relaunch()
    state.close()
    return state.snapshot()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Operyn Elite desktop shell")
    parser.add_argument("--smoke-test", action="store_true", help="Run non-interactive launch/close/relaunch check")
    args = parser.parse_args(argv)
    if args.smoke_test:
        print(json.dumps(run_smoke_test()))
        return 0
    return run_interactive(DesktopAppState())


if __name__ == "__main__":
    raise SystemExit(main())
