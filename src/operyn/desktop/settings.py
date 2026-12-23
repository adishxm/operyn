#!/usr/bin/env python3
"""P017 application settings, accessibility options, keyboard shortcuts & emergency stop."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

DEFAULT_SHORTCUTS = {
    "emergency_stop": "Ctrl+Shift+Escape",
    "command_palette": "Ctrl+K",
    "toggle_logs": "Ctrl+`",
    "focus_chat": "Ctrl+1",
}


@dataclass
class AppSettings:
    theme: str = "dark_high_contrast"
    font_scale: float = 1.0
    reduced_motion: bool = True
    owner_ram_reserve_mib: int = 2048
    owner_disk_reserve_gb: int = 15
    shortcuts: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_SHORTCUTS))

    def validate(self) -> None:
        if not 0.75 <= self.font_scale <= 2.0:
            raise ValueError("font_scale must be between 0.75 and 2.0")
        if self.owner_ram_reserve_mib < 512:
            raise ValueError("owner_ram_reserve_mib must be >= 512")
        if self.owner_disk_reserve_gb < 5:
            raise ValueError("owner_disk_reserve_gb must be >= 5")
        if "emergency_stop" not in self.shortcuts or not self.shortcuts["emergency_stop"]:
            raise ValueError("emergency_stop shortcut cannot be unbound")
        vals = list(self.shortcuts.values())
        if len(vals) != len(set(vals)):
            raise ValueError("Duplicate keyboard shortcut binding")

    def save(self, path: Path) -> None:
        self.validate()
        path.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8", newline="\n")

    @classmethod
    def load(cls, path: Path) -> "AppSettings":
        obj = cls(**json.loads(path.read_text(encoding="utf-8")))
        obj.validate()
        return obj
