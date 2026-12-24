"""P079 live virtual desktop frame-stream metadata & workspace selection (fixture)."""
from __future__ import annotations

class DesktopStreamBroker:
    def __init__(self) -> None:
        self.selected: str | None = None
        self.frames: dict[str, list[dict]] = {}
    def push_frame(self, ws_id: str, seq: int, width: int, height: int) -> None:
        self.frames.setdefault(ws_id, []).append({"seq": seq, "w": width, "h": height})
    def select(self, ws_id: str) -> dict:
        if ws_id not in self.frames: raise KeyError(f"No active stream for {ws_id}")
        self.selected = ws_id
        return self.frames[ws_id][-1]
