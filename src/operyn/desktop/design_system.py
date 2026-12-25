#!/usr/bin/env python3
"""P014 design system tokens, contrast checks, and desktop workspace navigation.

Updated to the approved Operyn Elite purple/charcoal monospace visual identity
while preserving NAV_PANELS, WorkspaceRouter, and WCAG AA contrast invariants.
"""
from __future__ import annotations

from dataclasses import dataclass

TOKENS = {
    "bg_primary": "#0D0D0F",
    "bg_surface": "#141418",
    "fg_primary": "#F3F3F6",
    "fg_muted": "#B4B4BE",
    "accent": "#A78BFA",
    "danger": "#F87171",
    "success": "#34D399",
    "font_ui": "Cascadia Mono",
    "font_mono": "Cascadia Mono",
    "spacing_unit_px": 4,
}

NAV_PANELS = ("chat", "tasks", "explorer", "logs", "artifacts", "approvals", "settings")


def _luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast_ratio(c1: str, c2: str) -> float:
    l1, l2 = sorted([_luminance(c1), _luminance(c2)], reverse=True)
    return round((l1 + 0.05) / (l2 + 0.05), 2)


@dataclass
class WorkspaceRouter:
    active: str = "chat"
    history: list[str] | None = None

    def __post_init__(self) -> None:
        if self.history is None:
            self.history = [self.active]

    def navigate(self, panel: str) -> str:
        if panel not in NAV_PANELS:
            raise ValueError(f"Unknown panel: {panel!r}")
        self.active = panel
        self.history.append(panel)
        return panel

    def back(self) -> str:
        if len(self.history) > 1:
            self.history.pop()
            self.active = self.history[-1]
        return self.active
