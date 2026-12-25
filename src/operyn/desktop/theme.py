#!/usr/bin/env python3
"""Central purple/charcoal monospace theme tokens for Operyn Elite.

Follows the approved Operyn Elite purple monospace visual authority:
  - Neutral obsidian/graphite surfaces (#0B0B0D, #0D0D0F, #141418, #1B1B21)
  - Subtle hairline borders (#26262E / #363642)
  - Restrained violet/purple accent (#A78BFA) and lavender gradient CTA
  - Semantic green/amber/red strictly reserved for real status indicators
  - Unified monospace typography (JetBrains Mono -> Cascadia Mono -> Consolas)
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

# Surfaces & Neutral Graphite Base
BG_CHROME = "#0A0A0C"
BG_SIDEBAR = "#0B0B0D"
BG_BASE = "#0D0D0F"
BG_SURFACE = "#141418"
BG_CARD = "#17171C"
BG_ELEVATED = "#1E1E25"
BG_HOVER = "#26262F"
BG_INPUT = "#101014"
BG_SELECTED = "#1E192E"

# Borders
BORDER = "#26262E"
BORDER_STRONG = "#353542"
BORDER_ACCENT = "#7C3AED"
BORDER_SOFT = "#1F1F26"

# Text Hierarchy
FG_PRIMARY = "#F3F3F6"
FG_SECONDARY = "#B4B4BE"
FG_MUTED = "#858591"
FG_DIM = "#646470"
FG_ON_ACCENT = "#110B22"

# Brand Accent (Restrained Violet / Purple — NO red-orange brand accents!)
ACCENT = "#A78BFA"
ACCENT_BRIGHT = "#C4B5FD"
ACCENT_MID = "#8B5CF6"
ACCENT_DEEP = "#6D28D9"
ACCENT_GLOW = "#2E1F5E"
GRAD_START = "#9D7CF4"
GRAD_END = "#C0A4FA"

# Semantic Status Colors (icon + label paired everywhere)
SUCCESS = "#34D399"
SUCCESS_BG = "#0C211A"
SUCCESS_BORDER = "#18523E"

WARNING = "#FBBF24"
WARNING_BG = "#241B08"
WARNING_BORDER = "#634A12"

DANGER = "#F87171"
DANGER_BG = "#261114"
DANGER_BORDER = "#66252B"

INFO = "#A78BFA"
INFO_BG = "#1B1530"
INFO_BORDER = "#493280"

# Spacing scale (px)
SP_XS = 4
SP_SM = 8
SP_MD = 12
SP_LG = 16
SP_XL = 24
SP_2XL = 32

# Corner radii (px)
R_SM = 6
R_MD = 8
R_LG = 12
R_PILL = 999

# Motion durations (ms) — instant when reduced_motion=True
MOTION_FAST_MS = 120
MOTION_BASE_MS = 180
MOTION_SLOW_MS = 220

# Preferred monospace fallback chain
MONO_PREFS = ("JetBrains Mono", "Cascadia Mono", "Consolas", "Courier New")


def resolve_mono_font(root: tk.Misc | None = None) -> str:
    """Resolve the best installed monospace font on this machine."""
    try:
        available = set(tkfont.families(root))
    except Exception:
        available = set()
    for name in MONO_PREFS:
        if name in available:
            return name
    return "Consolas"


class FontScale:
    """Consistent monospace font hierarchy using weight & size only (no mixed families)."""

    def __init__(self, family: str, scale: float = 1.0):
        self.family = family
        self.scale = max(0.75, min(1.6, float(scale)))

    def _sz(self, pt: int) -> int:
        return max(7, int(round(pt * self.scale)))

    @property
    def wordmark(self) -> tuple[str, int, str]:
        return (self.family, self._sz(13), "bold")

    @property
    def h1(self) -> tuple[str, int, str]:
        return (self.family, self._sz(18), "bold")

    @property
    def h2(self) -> tuple[str, int, str]:
        return (self.family, self._sz(12), "bold")

    @property
    def h3(self) -> tuple[str, int, str]:
        return (self.family, self._sz(10), "bold")

    @property
    def body(self) -> tuple[str, int]:
        return (self.family, self._sz(9))

    @property
    def body_bold(self) -> tuple[str, int, str]:
        return (self.family, self._sz(9), "bold")

    @property
    def small(self) -> tuple[str, int]:
        return (self.family, self._sz(8))

    @property
    def small_bold(self) -> tuple[str, int, str]:
        return (self.family, self._sz(8), "bold")

    @property
    def micro(self) -> tuple[str, int]:
        return (self.family, self._sz(7))

    @property
    def micro_bold(self) -> tuple[str, int, str]:
        return (self.family, self._sz(7), "bold")
