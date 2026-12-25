#!/usr/bin/env python3
"""Operyn Elite native Windows desktop workbench — purple/charcoal monospace redesign.

Visual authority: revised Operyn Elite purple monospace 3-pane mockup.
  - Pure obsidian/graphite surfaces (#0A0A0C, #0B0B0D, #0D0D0F, #141418, #17171C)
  - Subtle hairline borders (#26262E / #353542)
  - Restrained violet/purple accent (#A78BFA) & lavender gradient New task / Send CTAs
  - Unified monospace typography (JetBrains Mono -> Cascadia Mono -> Consolas)
  - Parallel Worker DAG canvas (Master Planner -> Worker 01 / Worker 02 -> Finalizer)
  - Zero mock state: every action drives OperynService and real SQLite/WAL persistence.
"""
from __future__ import annotations

import os
import shlex
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any, Callable

_SRC_DIR = str(Path(__file__).resolve().parents[2])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from operyn.app_service import APP_VERSION, OperynService
from operyn.desktop import theme as T
from operyn.desktop.components import (
    AvatarBadge,
    CommandPaletteDialog,
    ExecutionDagCanvas,
    GradientButton,
    StatusPill,
    make_orb_photo,
)
from operyn.models.providers import PROVIDER_TEMPLATES, ROLES
from operyn.models.router import FIXTURE_ID

NAV_PRIMARY: list[tuple[str, str, str]] = [
    ("agents", "⟁", "Agents"),
    ("vms", "▢", "Virtual computers"),
    ("cce", "◈", "Knowledge"),
    ("planner", "☑", "Tasks"),
    ("approvals", "⛨", "Approvals"),
    ("team", "◎", "Team / Mesh"),
    ("governance", "≡", "Governance"),
    ("settings", "⚙", "Settings"),
]

# Full route list for Ctrl+1..9 and history/palette
ALL_PANELS = (
    "chat", "planner", "orchestrator", "workers", "vms", "finalizer",
    "cce", "explorer", "resources", "approvals", "team", "governance", "settings", "agents",
)


def _enable_dpi_awareness() -> None:
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                import ctypes
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


class OperynWorkbenchApp:
    """Redesigned 3-pane purple/charcoal monospace desktop workbench for Operyn Elite."""

    def __init__(
        self,
        root: tk.Tk,
        service: OperynService | None = None,
        data_dir: Path | str | None = None,
        on_close_callback: Callable[[], None] | None = None,
        defer_live_probe: bool = False,
    ):
        self.root = root
        self.service = service if service is not None else OperynService(data_dir=data_dir)
        self._owns_service = service is None
        self._on_close_callback = on_close_callback
        self._defer_live_probe = defer_live_probe
        self.active_panel: str = "chat"
        self._nav_history: list[str] = ["chat"]
        self._nav_idx: int = 0
        self._sidebar_collapsed: bool = False
        self._inspector_visible: bool = True
        self._activity_filter: str = "All"
        self._toasts: list[dict[str, str]] = []
        self._destroyed: bool = False
        self._editing_profile_id: str | None = None

        # Resolved monospace font scale (single family everywhere!)
        mono_family = T.resolve_mono_font(self.root)
        self.fonts = T.FontScale(mono_family, scale=self.service.settings.font_scale)
        self._orb_photo = make_orb_photo(26, T.BG_CARD)

        self.nav_buttons: dict[str, tk.Frame] = {}
        self.nav_labels: dict[str, tk.Label] = {}
        self.nav_badges: dict[str, tk.Label] = {}
        self.panels: dict[str, tk.Frame] = {}
        self._proj_row_widgets: list[tk.Widget] = []

        # Status StringVars (kept backwards compatible for tests!)
        self.status_var = tk.StringVar(value="Local workspace · FIXTURE (offline)")
        self.project_var = tk.StringVar(value="")
        self.model_var = tk.StringVar(value="")
        self.badge_var = tk.StringVar(value="● Local workspace · FIXTURE (offline)")
        self.meter_var = tk.StringVar(value="0 tok · $0.0000")
        self.branch_var = tk.StringVar(value="branch: (none)")
        self.sidebar_gov_var = tk.StringVar(value="")
        self.res_mini_var = tk.StringVar(value="CPU — | RAM —")
        self.offline_var = tk.BooleanVar(value=self.service.offline_mode)

        self._configure_window()
        self._configure_styles()
        self._build_layout()
        self._bind_shortcuts()

        # Seed honest initial toast cards matching mockup style
        self._push_toast("warning", "Virtual computer not connected", "No kernel VM available on Baymax; open Virtual computers for details.")
        self.show_panel("chat")
        self.refresh_all()

        if not self._defer_live_probe:
            self.root.after(250, self._refresh_resources_async)

    # ------------------------------------------------------------------ window & theme
    def _configure_window(self) -> None:
        self.root.title("Operyn Elite — Local-First Desktop Workbench")
        self.root.geometry("1440x860")
        self.root.minsize(1024, 680)
        self.root.configure(bg=T.BG_BASE)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        f = self.fonts.body
        fb = self.fonts.body_bold
        style.configure(".", background=T.BG_BASE, foreground=T.FG_PRIMARY, font=f)
        style.configure("TFrame", background=T.BG_BASE)
        style.configure("TLabel", background=T.BG_BASE, foreground=T.FG_PRIMARY, font=f)
        style.configure(
            "TCombobox",
            fieldbackground=T.BG_INPUT,
            background=T.BG_ELEVATED,
            foreground=T.FG_PRIMARY,
            arrowcolor=T.FG_SECONDARY,
            bordercolor=T.BORDER_STRONG,
            font=f,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", T.BG_INPUT)],
            foreground=[("readonly", T.FG_PRIMARY)],
            selectbackground=[("readonly", T.BG_INPUT)],
            selectforeground=[("readonly", T.FG_PRIMARY)],
        )
        style.configure(
            "Treeview",
            background=T.BG_CARD,
            foreground=T.FG_PRIMARY,
            fieldbackground=T.BG_CARD,
            borderwidth=0,
            rowheight=26,
            font=f,
        )
        style.configure(
            "Treeview.Heading",
            background=T.BG_ELEVATED,
            foreground=T.ACCENT,
            font=self.fonts.small_bold,
            borderwidth=0,
            relief="flat",
        )
        style.map("Treeview", background=[("selected", T.BG_SELECTED)], foreground=[("selected", T.ACCENT_BRIGHT)])
        style.configure(
            "Operyn.Horizontal.TProgressbar",
            troughcolor=T.BG_ELEVATED,
            background=T.ACCENT,
            thickness=8,
            borderwidth=0,
        )
        style.configure("TNotebook", background=T.BG_BASE, borderwidth=0)
        style.configure("TNotebook.Tab", background=T.BG_SURFACE, foreground=T.FG_SECONDARY, padding=[12, 6], font=fb, borderwidth=0)
        style.map("TNotebook.Tab", background=[("selected", T.BG_SELECTED)], foreground=[("selected", T.ACCENT_BRIGHT)])

    def _btn(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], Any],
        *,
        kind: str = "ghost",  # ghost | primary | success | warning | danger | pill
        padx: int = 10,
        pady: int = 5,
    ) -> tk.Button:
        pal = {
            "primary": (T.ACCENT_DEEP, T.FG_PRIMARY, T.ACCENT_MID, T.ACCENT),
            "success": (T.SUCCESS_BG, T.SUCCESS, "#123428", T.SUCCESS_BORDER),
            "warning": (T.WARNING_BG, T.WARNING, "#36280B", T.WARNING_BORDER),
            "danger": (T.DANGER_BG, T.DANGER, "#38161B", T.DANGER_BORDER),
            "pill": (T.BG_ELEVATED, T.FG_PRIMARY, T.BG_HOVER, T.BORDER_STRONG),
            "ghost": (T.BG_SURFACE, T.FG_SECONDARY, T.BG_HOVER, T.BORDER),
        }
        bg, fg, abg, bd = pal.get(kind, pal["ghost"])
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=abg,
            activeforeground=fg,
            relief="flat",
            bd=0,
            cursor="hand2",
            padx=padx,
            pady=pady,
            font=self.fonts.small_bold if kind in {"primary", "success", "danger"} else self.fonts.small,
            highlightthickness=1,
            highlightbackground=bd,
            highlightcolor=T.ACCENT,
        )

    def _card(self, parent: tk.Misc, title: str | None = None, pady: tuple[int, int] = (0, 8), bg: str = T.BG_CARD) -> tk.Frame:
        frame = tk.Frame(parent, bg=bg, highlightthickness=1, highlightbackground=T.BORDER, padx=12, pady=10)
        frame.pack(fill="x", pady=pady)
        if title:
            tk.Label(frame, text=title, bg=bg, fg=T.ACCENT, font=self.fonts.small_bold, anchor="w").pack(fill="x", pady=(0, 6))
        return frame

    def _textbox(self, parent: tk.Misc, height: int = 8, readonly: bool = True, bg: str = T.BG_INPUT) -> scrolledtext.ScrolledText:
        txt = scrolledtext.ScrolledText(
            parent,
            height=height,
            bg=bg,
            fg=T.FG_PRIMARY,
            insertbackground=T.ACCENT,
            selectbackground=T.BG_SELECTED,
            selectforeground=T.ACCENT_BRIGHT,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=T.BORDER,
            highlightcolor=T.BORDER_ACCENT,
            wrap="word",
            font=self.fonts.body,
            padx=10,
            pady=8,
            spacing1=1,
            spacing3=2,
        )
        if readonly:
            txt.configure(state="disabled")
        return txt

    def _set_text(self, widget: tk.Text, content: str, readonly: bool = True) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        if readonly:
            widget.configure(state="disabled")

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-Shift-Escape>", lambda _e: self._on_emergency_stop())
        self.root.bind("<Control-k>", lambda _e: self._open_command_palette())
        self.root.bind("<Control-K>", lambda _e: self._open_command_palette())
        self.root.bind("<Control-Return>", lambda _e: self._on_send_prompt() if self.active_panel == "chat" else None)
        ctrl_map = ["chat", "planner", "orchestrator", "workers", "finalizer", "cce", "explorer", "resources", "approvals"]
        for i, key in enumerate(ctrl_map, start=1):
            self.root.bind(f"<Control-Key-{i}>", lambda _e, k=key: self.show_panel(k))

    # ------------------------------------------------------------------ 3-pane shell matching mockup
    def _build_layout(self) -> None:
        outer = tk.Frame(self.root, bg=T.BG_BASE)
        outer.pack(fill="both", expand=True)

        # ---- LEFT SIDEBAR ----
        self.sidebar = tk.Frame(outer, bg=T.BG_SIDEBAR, width=228, highlightthickness=1, highlightbackground=T.BORDER)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        self._build_sidebar()

        # ---- RIGHT SIDE (TOP BAR + MAIN + INSPECTOR) ----
        right_shell = tk.Frame(outer, bg=T.BG_BASE)
        right_shell.pack(side="left", fill="both", expand=True)

        # Top Chrome Bar
        topbar = tk.Frame(right_shell, bg=T.BG_CHROME, height=44, padx=12, pady=6, highlightthickness=1, highlightbackground=T.BORDER)
        topbar.pack(side="top", fill="x")
        topbar.pack_propagate(False)

        # Left nav arrows + collapse toggles
        tb_left = tk.Frame(topbar, bg=T.BG_CHROME)
        tb_left.pack(side="left")
        self._btn(tb_left, "◧", self._toggle_sidebar, padx=6, pady=2).pack(side="left", padx=(0, 6))
        self._btn(tb_left, "‹", self._go_back, padx=6, pady=2).pack(side="left", padx=(0, 2))
        self._btn(tb_left, "›", self._go_forward, padx=6, pady=2).pack(side="left")

        # Center honest status pill (matching mockup's top pill)
        self.badge_lbl = tk.Label(
            topbar,
            textvariable=self.badge_var,
            bg=T.BG_SURFACE,
            fg=T.SUCCESS,
            font=self.fonts.micro_bold,
            padx=12,
            pady=4,
            highlightthickness=1,
            highlightbackground=T.BORDER_STRONG,
        )
        self.badge_lbl.pack(side="left", expand=True)

        # Right subtle controls: Activity toggle + Reset Halt + Emergency Stop
        tb_right = tk.Frame(topbar, bg=T.BG_CHROME)
        tb_right.pack(side="right")
        self._btn(tb_right, "Activity ◨", self._toggle_inspector, padx=7, pady=2).pack(side="left", padx=(0, 6))
        self.btn_reset_stop = self._btn(tb_right, "Reset", self._on_reset_emergency_stop, kind="success", padx=7, pady=2)
        self.btn_reset_stop.pack(side="left", padx=(0, 4))
        self.btn_emergency_stop = self._btn(tb_right, "STOP", self._on_emergency_stop, kind="danger", padx=8, pady=2)
        self.btn_emergency_stop.pack(side="left")

        # Middle split: Main Content + Right Live Activity Inspector
        body = tk.Frame(right_shell, bg=T.BG_BASE)
        body.pack(side="top", fill="both", expand=True)

        self.inspector = tk.Frame(body, bg=T.BG_SIDEBAR, width=292, highlightthickness=1, highlightbackground=T.BORDER)
        self.inspector.pack(side="right", fill="y")
        self.inspector.pack_propagate(False)
        self._build_inspector()

        self.content = tk.Frame(body, bg=T.BG_BASE, padx=20, pady=14)
        self.content.pack(side="left", fill="both", expand=True)

        # Build all panels (all 13 routes + unified Agents hub)
        self._build_chat_panel()
        self._build_agents_panel()
        self._build_planner_panel()
        self._build_orchestrator_panel()
        self._build_workers_panel()
        self._build_vms_panel()
        self._build_finalizer_panel()
        self._build_cce_panel()
        self._build_explorer_panel()
        self._build_resources_panel()
        self._build_approvals_panel()
        self._build_team_panel()
        self._build_governance_panel()
        self._build_settings_panel()

        # Subtle bottom status bar
        statusbar = tk.Frame(right_shell, bg=T.BG_CHROME, height=24, padx=12, pady=2, highlightthickness=1, highlightbackground=T.BORDER)
        statusbar.pack(side="bottom", fill="x")
        self.status_lbl = tk.Label(statusbar, textvariable=self.status_var, bg=T.BG_CHROME, fg=T.FG_MUTED, font=self.fonts.micro, anchor="w")
        self.status_lbl.pack(side="left", fill="x", expand=True)
        tk.Label(statusbar, textvariable=self.branch_var, bg=T.BG_CHROME, fg=T.ACCENT, font=self.fonts.micro).pack(side="right", padx=(10, 0))
        tk.Label(statusbar, textvariable=self.meter_var, bg=T.BG_CHROME, fg=T.FG_MUTED, font=self.fonts.micro).pack(side="right", padx=(10, 0))

    def _build_sidebar(self) -> None:
        # Wordmark: operyn. [ELITE]
        wm = tk.Frame(self.sidebar, bg=T.BG_SIDEBAR, padx=14, pady=12)
        wm.pack(fill="x")
        tk.Label(wm, text="operyn.", bg=T.BG_SIDEBAR, fg=T.FG_PRIMARY, font=self.fonts.wordmark).pack(side="left")
        tk.Label(
            wm, text="ELITE", bg=T.INFO_BG, fg=T.ACCENT_BRIGHT, font=self.fonts.micro_bold,
            padx=6, pady=2, highlightthickness=1, highlightbackground=T.BORDER_ACCENT,
        ).pack(side="left", padx=(8, 0))

        # Gradient "+ New task" CTA button (exact mockup focal point!)
        cta_wrap = tk.Frame(self.sidebar, bg=T.BG_SIDEBAR, padx=12)
        cta_wrap.pack(fill="x", pady=(0, 8))
        self.btn_new_task_cta = GradientButton(
            cta_wrap, "+ New task", self._on_new_task_cta, self.fonts,
            width=202, height=34, radius=8, bg_outer=T.BG_SIDEBAR,
        )
        self.btn_new_task_cta.pack(fill="x")

        # Search / Command Palette pill
        srch = tk.Frame(self.sidebar, bg=T.BG_INPUT, padx=10, pady=6, highlightthickness=1, highlightbackground=T.BORDER, cursor="hand2")
        srch.pack(fill="x", padx=12, pady=(0, 12))
        s_lbl = tk.Label(srch, text="⌕ Search", bg=T.BG_INPUT, fg=T.FG_MUTED, font=self.fonts.small, cursor="hand2")
        s_lbl.pack(side="left")
        k_lbl = tk.Label(srch, text="Ctrl K", bg=T.BG_ELEVATED, fg=T.FG_SECONDARY, font=self.fonts.micro, padx=5, pady=1, cursor="hand2")
        k_lbl.pack(side="right")
        for w in (srch, s_lbl, k_lbl):
            w.bind("<Button-1>", lambda _e: self._open_command_palette())

        # Bottom profile & Local resources pinned FIRST so never clipped
        bottom = tk.Frame(self.sidebar, bg=T.BG_SIDEBAR, padx=10, pady=8)
        bottom.pack(side="bottom", fill="x")

        res_card = tk.Frame(bottom, bg=T.BG_CARD, padx=10, pady=7, highlightthickness=1, highlightbackground=T.BORDER, cursor="hand2")
        res_card.pack(fill="x", pady=(8, 0))
        r_top = tk.Frame(res_card, bg=T.BG_CARD, cursor="hand2")
        r_top.pack(fill="x")
        r_dot = tk.Label(r_top, text="● Local resources", bg=T.BG_CARD, fg=T.SUCCESS, font=self.fonts.micro_bold, cursor="hand2")
        r_dot.pack(side="left")
        r_arr = tk.Label(r_top, text="›", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small, cursor="hand2")
        r_arr.pack(side="right")
        r_sub = tk.Label(res_card, textvariable=self.res_mini_var, bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.micro, anchor="w", cursor="hand2")
        r_sub.pack(fill="x", pady=(2, 0))
        for w in (res_card, r_top, r_dot, r_arr, r_sub):
            w.bind("<Button-1>", lambda _e: self.show_panel("resources"))

        # Profile row (AS Aditya Sharma)
        prof_row = tk.Frame(bottom, bg=T.BG_SIDEBAR, padx=2, pady=4)
        prof_row.pack(fill="x", side="top", pady=(0, 2))
        AvatarBadge(prof_row, "AS", self.fonts, size=26, bg_outer=T.BG_SIDEBAR).pack(side="left", padx=(0, 8))
        tk.Label(prof_row, text="Aditya Sharma", bg=T.BG_SIDEBAR, fg=T.FG_PRIMARY, font=self.fonts.small_bold).pack(side="left")

        # Workspace / Projects group
        ws_hdr = tk.Frame(self.sidebar, bg=T.BG_SIDEBAR, padx=12)
        ws_hdr.pack(fill="x", pady=(2, 4))
        ws_lbl = tk.Label(ws_hdr, text="▣ Workspace  ▾", bg=T.BG_SIDEBAR, fg=T.FG_PRIMARY, font=self.fonts.small_bold, cursor="hand2")
        ws_lbl.pack(side="left")
        ws_lbl.bind("<Button-1>", lambda _e: self.show_panel("chat"))
        self.btn_new_demo = self._btn(ws_hdr, "+ Demo", self._on_create_demo, kind="pill", padx=5, pady=1)
        self.btn_new_demo.pack(side="right")

        self.proj_list_frame = tk.Frame(self.sidebar, bg=T.BG_SIDEBAR, padx=10)
        self.proj_list_frame.pack(fill="x", pady=(0, 8))

        # Divider
        tk.Frame(self.sidebar, bg=T.BORDER_SOFT, height=1).pack(fill="x", padx=12, pady=(2, 6))

        # Primary navigation items
        for key, icon, label in NAV_PRIMARY:
            row = tk.Frame(self.sidebar, bg=T.BG_SIDEBAR, padx=10, pady=6, highlightthickness=1, highlightbackground=T.BG_SIDEBAR, cursor="hand2")
            row.pack(fill="x", padx=8, pady=1)
            lbl = tk.Label(row, text=f"{icon}  {label}", bg=T.BG_SIDEBAR, fg=T.FG_SECONDARY, font=self.fonts.small, anchor="w", cursor="hand2")
            lbl.pack(side="left", fill="x", expand=True)
            badge = tk.Label(row, text="", bg=T.BG_ELEVATED, fg=T.FG_PRIMARY, font=self.fonts.micro_bold, padx=5, pady=0)
            if key in {"planner", "approvals", "team"}:
                badge.pack(side="right")
            for w in (row, lbl, badge):
                w.bind("<Button-1>", lambda _e, k=key: self.show_panel(k))
            self.nav_buttons[key] = row
            self.nav_labels[key] = lbl
            self.nav_badges[key] = badge

        # Subtle hidden-compatible project/model combobox backing fields used by existing tests
        self._project_map: dict[str, str] = {}
        self._model_map: dict[str, str] = {}

    def _build_inspector(self) -> None:
        # ---- Live activity section ----
        hdr = tk.Frame(self.inspector, bg=T.BG_SIDEBAR, padx=14, pady=12)
        hdr.pack(fill="x")
        tk.Label(hdr, text="∿ Live activity", bg=T.BG_SIDEBAR, fg=T.FG_PRIMARY, font=self.fonts.h3).pack(side="left")

        # Filter pills: All | Agents | Tasks | System
        pills_row = tk.Frame(self.inspector, bg=T.BG_SIDEBAR, padx=12)
        pills_row.pack(fill="x", pady=(0, 8))
        self._act_pill_btns: dict[str, tk.Button] = {}
        for f_name in ("All", "Agents", "Tasks", "System"):
            b = tk.Button(
                pills_row, text=f_name, command=lambda fn=f_name: self._set_activity_filter(fn),
                relief="flat", bd=0, cursor="hand2", font=self.fonts.micro_bold, padx=8, pady=3,
                bg=T.GRAD_START if f_name == "All" else T.BG_ELEVATED,
                fg=T.FG_ON_ACCENT if f_name == "All" else T.FG_SECONDARY,
                activebackground=T.ACCENT, activeforeground=T.FG_ON_ACCENT,
            )
            b.pack(side="left", padx=(0, 4))
            self._act_pill_btns[f_name] = b

        # Timeline canvas/frame
        self.activity_frame = tk.Frame(self.inspector, bg=T.BG_SIDEBAR, padx=12)
        self.activity_frame.pack(fill="both", expand=True)

        # ---- Bottom Toast Stack pinned first ----
        self.toast_frame = tk.Frame(self.inspector, bg=T.BG_SIDEBAR, padx=12, pady=8)
        self.toast_frame.pack(side="bottom", fill="x")

        # ---- Virtual computers mini status card ----
        vc_wrap = tk.Frame(self.inspector, bg=T.BG_SIDEBAR, padx=12, pady=6)
        vc_wrap.pack(side="bottom", fill="x")
        tk.Label(vc_wrap, text="▢ Virtual computers", bg=T.BG_SIDEBAR, fg=T.FG_PRIMARY, font=self.fonts.small_bold, anchor="w").pack(fill="x", pady=(0, 4))
        vc_card = tk.Frame(vc_wrap, bg=T.BG_CARD, padx=10, pady=8, highlightthickness=1, highlightbackground=T.BORDER, cursor="hand2")
        vc_card.pack(fill="x")
        vc_top = tk.Frame(vc_card, bg=T.BG_CARD)
        vc_top.pack(fill="x")
        tk.Label(vc_top, text="VC-Baymax-01", bg=T.BG_CARD, fg=T.FG_PRIMARY, font=self.fonts.small_bold).pack(side="left")
        self.vc_mini_pill = StatusPill(vc_top, "Offline", self.fonts, "accent")
        self.vc_mini_pill.pack(side="right")
        self.vc_mini_sub = tk.Label(vc_card, text="● Kernel VM unavailable (cap 0)", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.micro, anchor="w")
        self.vc_mini_sub.pack(fill="x", pady=(3, 0))
        self.vc_mini_hw = tk.Label(vc_card, text="CPU —   RAM —", bg=T.BG_CARD, fg=T.FG_DIM, font=self.fonts.micro, anchor="w")
        self.vc_mini_hw.pack(fill="x", pady=(1, 0))
        for w in (vc_card, vc_top, self.vc_mini_sub, self.vc_mini_hw):
            w.bind("<Button-1>", lambda _e: self.show_panel("vms"))

    def _new_panel(self, key: str, breadcrumb: str, title: str, subtitle: str) -> tk.Frame:
        p = tk.Frame(self.content, bg=T.BG_BASE)
        if breadcrumb:
            tk.Label(p, text=breadcrumb, bg=T.BG_BASE, fg=T.FG_MUTED, font=self.fonts.micro, anchor="w").pack(fill="x")
        tk.Label(p, text=title, bg=T.BG_BASE, fg=T.FG_PRIMARY, font=self.fonts.h1, anchor="w").pack(fill="x", pady=(2, 0))
        tk.Label(p, text=subtitle, bg=T.BG_BASE, fg=T.FG_MUTED, font=self.fonts.small, anchor="w").pack(fill="x", pady=(2, 10))
        self.panels[key] = p
        return p

    # ------------------------------------------------------------------ 1. Workspace / Chat (exact mockup hero!)
    def _build_chat_panel(self) -> None:
        p = tk.Frame(self.content, bg=T.BG_BASE)
        self.panels["chat"] = p

        # Breadcrumb + big monospace title + subtitle
        self.chat_breadcrumb = tk.Label(p, text="Workspace / Local", bg=T.BG_BASE, fg=T.FG_MUTED, font=self.fonts.micro, anchor="w")
        self.chat_breadcrumb.pack(fill="x")
        self.chat_title = tk.Label(p, text="Operyn Elite", bg=T.BG_BASE, fg=T.FG_PRIMARY, font=self.fonts.h1, anchor="w")
        self.chat_title.pack(fill="x", pady=(2, 0))
        self.chat_subtitle = tk.Label(p, text="Plan, orchestrate, verify, and ship locally — purple monospace workbench.", bg=T.BG_BASE, fg=T.FG_MUTED, font=self.fonts.small, anchor="w")
        self.chat_subtitle.pack(fill="x", pady=(2, 10))

        # Execution plan card with real parallel Worker DAG canvas
        plan_card = tk.Frame(p, bg=T.BG_CARD, padx=14, pady=10, highlightthickness=1, highlightbackground=T.BORDER)
        plan_card.pack(fill="x", pady=(0, 8))
        pc_hdr = tk.Frame(plan_card, bg=T.BG_CARD)
        pc_hdr.pack(fill="x", pady=(0, 4))
        self._orb_lbl = tk.Label(pc_hdr, image=self._orb_photo, bg=T.BG_CARD)
        self._orb_lbl.pack(side="left", padx=(0, 8))
        tk.Label(pc_hdr, text="Operyn (Master Planner)", bg=T.BG_CARD, fg=T.FG_PRIMARY, font=self.fonts.small_bold).pack(side="left")
        self.plan_pill = StatusPill(pc_hdr, "Idle", self.fonts, "neutral")
        self.plan_pill.pack(side="left", padx=(8, 0))
        self.btn_quick_plan = self._btn(pc_hdr, "Create Plan →", self._on_create_plan, kind="primary", padx=8, pady=2)
        self.btn_quick_plan.pack(side="right")
        self._btn(pc_hdr, "Show files", lambda: self.show_panel("explorer"), kind="ghost", padx=7, pady=2).pack(side="right", padx=(0, 6))

        self.dag_canvas = ExecutionDagCanvas(plan_card, self.fonts, height=118)
        self.dag_canvas.pack(fill="x", pady=(4, 2))

        # Evidence footer bar
        ev_bar = tk.Frame(plan_card, bg=T.BG_INPUT, padx=10, pady=4, highlightthickness=1, highlightbackground=T.BORDER_SOFT)
        ev_bar.pack(fill="x", pady=(4, 0))
        self.ev_summary_lbl = tk.Label(ev_bar, text="📎 Evidence (0 artifacts · 0 checkpoints)", bg=T.BG_INPUT, fg=T.FG_SECONDARY, font=self.fonts.micro)
        self.ev_summary_lbl.pack(side="left")
        self.btn_quick_demo = self._btn(ev_bar, "Cancel stream", lambda: self._set_status(f"Stream: {self.service.cancel_active_stream()}"), kind="ghost", padx=6, pady=1)
        self.btn_quick_demo.pack(side="right")

        # Conversation stream (monospace, clean dark card)
        self.chat_transcript = self._textbox(p, height=6, readonly=True, bg=T.BG_CARD)
        self.chat_transcript.pack(fill="both", expand=True, pady=(0, 8))

        # Rounded low-noise bottom composer (pack right_c FIRST so Send ↑ never clips at 1024x680!)
        comp = tk.Frame(p, bg=T.BG_CARD, padx=10, pady=7, highlightthickness=1, highlightbackground=T.BORDER_STRONG)
        comp.pack(fill="x")

        self._btn(comp, "📎", self._on_open_folder, kind="ghost", padx=7, pady=4).pack(side="left", padx=(0, 6))
        right_c = tk.Frame(comp, bg=T.BG_CARD)
        right_c.pack(side="right", padx=(6, 0))
        self.model_combo = ttk.Combobox(right_c, textvariable=self.model_var, state="readonly", width=22)
        self.model_combo.pack(side="left", padx=(0, 8))
        self.model_combo.bind("<<ComboboxSelected>>", self._on_model_selected)
        self.btn_send = GradientButton(
            right_c, "↑", self._on_send_prompt, self.fonts,
            width=36, height=32, radius=8, bg_outer=T.BG_CARD,
        )
        self.btn_send.pack(side="left")

        self.prompt_entry = tk.Text(
            comp, height=2, width=16, bg=T.BG_CARD, fg=T.FG_PRIMARY, insertbackground=T.ACCENT,
            relief="flat", bd=0, font=self.fonts.body, wrap="word", padx=4, pady=4,
        )
        self.prompt_entry.pack(side="left", fill="x", expand=True)

    # ------------------------------------------------------------------ 2. Agents Hub
    def _build_agents_panel(self) -> None:
        p = self._new_panel("agents", "Workspace / Agents", "Agents", "Master Planner, Orchestrator, parallel Workers, and Finalizer quick jump hub.")
        cards = tk.Frame(p, bg=T.BG_BASE)
        cards.pack(fill="x", pady=(0, 12))
        specs = [
            ("Master Planner", "Decompose prompts into parallel DAG waves with acceptance criteria.", "planner", "Open Planner →"),
            ("Orchestrator & Queue", "SQLite WAL durable queue, bounded scheduling, pause/cancel/retry.", "orchestrator", "Open Queue →"),
            ("Workers & Logs", "Scoped file ownership, real subprocess stdout/stderr & SHA-256 logs.", "workers", "Open Workers →"),
            ("Finalizer & Commit", "Disjoint conflict checks, real test gates, diffs & worker/* commits.", "finalizer", "Open Finalizer →"),
        ]
        for idx, (t, desc, target, cta) in enumerate(specs):
            c = tk.Frame(cards, bg=T.BG_CARD, padx=14, pady=12, highlightthickness=1, highlightbackground=T.BORDER)
            c.grid(row=idx // 2, column=idx % 2, sticky="nsew", padx=(0, 8 if idx % 2 == 0 else 0), pady=(0, 8))
            cards.columnconfigure(idx % 2, weight=1)
            tk.Label(c, text=t, bg=T.BG_CARD, fg=T.ACCENT_BRIGHT, font=self.fonts.h3, anchor="w").pack(fill="x")
            tk.Label(c, text=desc, bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small, anchor="w", justify="left", wraplength=340).pack(fill="x", pady=(4, 10))
            self._btn(c, cta, lambda tgt=target: self.show_panel(tgt), kind="primary").pack(anchor="w")

        role_card = self._card(p, "Live Role Assignments (configured in Settings → Role Routing)")
        self.agents_roles_text = self._textbox(role_card, height=9, readonly=True)
        self.agents_roles_text.pack(fill="x")

    # ------------------------------------------------------------------ 3. Planner
    def _build_planner_panel(self) -> None:
        p = self._new_panel("planner", "Workspace / Tasks / Planner", "Master Planner & Tasks", "DAG wave ordering, exclusive file ownership, acceptance criteria, and approval gate.")
        bar = tk.Frame(p, bg=T.BG_CARD, padx=12, pady=8, highlightthickness=1, highlightbackground=T.BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.plan_status_lbl = tk.Label(bar, text="Plan: NONE", bg=T.BG_CARD, fg=T.WARNING, font=self.fonts.body_bold)
        self.plan_status_lbl.pack(side="left")
        self.btn_reject_plan = self._btn(bar, "Reject", self._on_reject_plan, kind="danger")
        self.btn_reject_plan.pack(side="right")
        self.btn_approve_plan = self._btn(bar, "Approve Plan", self._on_approve_plan, kind="success")
        self.btn_approve_plan.pack(side="right", padx=(0, 6))
        self.btn_create_plan = self._btn(bar, "Create Plan", self._on_create_plan, kind="primary")
        self.btn_create_plan.pack(side="right", padx=(0, 6))
        self._btn(bar, "Orchestrator →", lambda: self.show_panel("orchestrator"), kind="ghost").pack(side="right", padx=(0, 6))

        cols = ("wave", "task_id", "title", "worker", "owned_files", "deps", "status")
        self.planner_tree = ttk.Treeview(p, columns=cols, show="headings", height=9)
        for c, w in [("wave", 55), ("task_id", 145), ("title", 250), ("worker", 85), ("owned_files", 110), ("deps", 120), ("status", 95)]:
            self.planner_tree.heading(c, text=c.upper())
            self.planner_tree.column(c, width=w, anchor="w")
        self.planner_tree.pack(fill="both", expand=True, pady=(0, 8))
        self.planner_detail = self._textbox(p, height=7, readonly=True)
        self.planner_detail.pack(fill="x")

    # ------------------------------------------------------------------ 4. Orchestrator
    def _build_orchestrator_panel(self) -> None:
        p = self._new_panel("orchestrator", "Workspace / Agents / Orchestrator", "Orchestrator & Queue", "Durable SQLite WAL queue, dependency status, pause/cancel/retry, and recovery testing.")
        bar = tk.Frame(p, bg=T.BG_CARD, padx=12, pady=8, highlightthickness=1, highlightbackground=T.BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.orch_state_lbl = tk.Label(bar, text="State: READY", bg=T.BG_CARD, fg=T.ACCENT, font=self.fonts.body_bold)
        self.orch_state_lbl.pack(side="left")
        self.btn_run_all = self._btn(bar, "Run All Ready", self._on_run_all_tasks, kind="primary")
        self.btn_run_all.pack(side="right")
        self.btn_run_next = self._btn(bar, "Run Next", self._on_run_next_task, kind="success")
        self.btn_run_next.pack(side="right", padx=(0, 6))
        self.btn_pause_orch = self._btn(bar, "Pause / Resume", self._on_toggle_pause)
        self.btn_pause_orch.pack(side="right", padx=(0, 6))
        self.btn_cancel_orch = self._btn(bar, "Cancel", self._on_cancel_orch, kind="danger")
        self.btn_cancel_orch.pack(side="right", padx=(0, 6))

        pc = self._card(p, "Execution Progress")
        self.orch_progress = ttk.Progressbar(pc, style="Operyn.Horizontal.TProgressbar", maximum=100, value=0)
        self.orch_progress.pack(fill="x")
        self.orch_progress_lbl = tk.Label(pc, text="0 / 0 tasks complete", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.micro, anchor="w")
        self.orch_progress_lbl.pack(fill="x", pady=(4, 0))

        cols = ("task_id", "wave", "worker", "attempt", "status", "last_error")
        self.orch_tree = ttk.Treeview(p, columns=cols, show="headings", height=10)
        for c, w in [("task_id", 155), ("wave", 55), ("worker", 90), ("attempt", 70), ("status", 105), ("last_error", 320)]:
            self.orch_tree.heading(c, text=c.upper())
            self.orch_tree.column(c, width=w, anchor="w")
        self.orch_tree.pack(fill="both", expand=True, pady=(0, 8))

        rb = tk.Frame(p, bg=T.BG_CARD, padx=12, pady=8, highlightthickness=1, highlightbackground=T.BORDER)
        rb.pack(fill="x")
        self.btn_retry_task = self._btn(rb, "Retry Selected Task", self._on_retry_selected)
        self.btn_retry_task.pack(side="left", padx=(0, 6))
        self.btn_sim_fail = self._btn(rb, "Inject Failure (test retry)", lambda: self._on_run_next_task(simulate_failure="model_timeout"), kind="warning")
        self.btn_sim_fail.pack(side="left")

    # ------------------------------------------------------------------ 5. Workers
    def _build_workers_panel(self) -> None:
        p = self._new_panel("workers", "Workspace / Agents / Workers", "Workers & Build Logs", "Scoped file ownership, real subprocess stdout/stderr logs, and policy-checked command runner.")
        cols = ("worker", "task_id", "owned_files", "status", "updated_at")
        self.worker_tree = ttk.Treeview(p, columns=cols, show="headings", height=5)
        for c, w in [("worker", 95), ("task_id", 160), ("owned_files", 170), ("status", 100), ("updated_at", 170)]:
            self.worker_tree.heading(c, text=c.upper())
            self.worker_tree.column(c, width=w, anchor="w")
        self.worker_tree.pack(fill="x", pady=(0, 8))

        cc = self._card(p, "Controlled Runner (blocks rm/del/format/shutdown/curl/wget)")
        row = tk.Frame(cc, bg=T.BG_CARD)
        row.pack(fill="x")
        self.cmd_entry = tk.Entry(row, bg=T.BG_INPUT, fg=T.FG_PRIMARY, insertbackground=T.ACCENT, relief="flat", font=self.fonts.body, highlightthickness=1, highlightbackground=T.BORDER)
        self.cmd_entry.insert(0, "python -m unittest discover -v")
        self.cmd_entry.pack(side="left", fill="x", expand=True, padx=(0, 8), ipady=4)
        self.btn_run_cmd = self._btn(row, "Run Command", self._on_run_custom_cmd, kind="primary")
        self.btn_run_cmd.pack(side="right")

        self.worker_logs = self._textbox(p, height=13, readonly=True)
        self.worker_logs.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 6. Virtual Computers
    def _build_vms_panel(self) -> None:
        p = self._new_panel("vms", "Workspace / Virtual computers", "Virtual Computers", "Real host hypervisor probe, capacity limits, egress policy, snapshots, takeover & console.")
        self.vm_banner = tk.Label(
            p, text="Probing Baymax hypervisor capabilities…", bg=T.WARNING_BG, fg=T.WARNING,
            font=self.fonts.small_bold, padx=10, pady=7, anchor="w", justify="left", wraplength=820,
            highlightthickness=1, highlightbackground=T.WARNING_BORDER,
        )
        self.vm_banner.pack(fill="x", pady=(0, 8))

        bar = tk.Frame(p, bg=T.BG_CARD, padx=10, pady=7, highlightthickness=1, highlightbackground=T.BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.btn_vm_probe = self._btn(bar, "Probe", self._on_vm_probe, kind="primary")
        self.btn_vm_probe.pack(side="left", padx=(0, 5))
        self.btn_vm_create_real = self._btn(bar, "Create Kernel VM", lambda: self._on_vm_create(require_kernel_vm=True), kind="warning")
        self.btn_vm_create_real.pack(side="left", padx=(0, 5))
        self.btn_vm_create_sbx = self._btn(bar, "Create Process Sandbox (NOT VM)", lambda: self._on_vm_create(require_kernel_vm=False), kind="pill")
        self.btn_vm_create_sbx.pack(side="left", padx=(0, 5))
        self.btn_vm_destroy = self._btn(bar, "Destroy", lambda: self._on_vm_action("destroy"), kind="danger")
        self.btn_vm_destroy.pack(side="right")

        cols = ("vm_id", "name", "mode", "kernel_vm", "state", "net", "controller", "gpu")
        self.vm_tree = ttk.Treeview(p, columns=cols, show="headings", height=5)
        for c, w in [("vm_id", 100), ("name", 120), ("mode", 200), ("kernel_vm", 75), ("state", 80), ("net", 75), ("controller", 80), ("gpu", 80)]:
            self.vm_tree.heading(c, text=c.upper())
            self.vm_tree.column(c, width=w, anchor="w")
        self.vm_tree.pack(fill="x", pady=(0, 6))
        self.vm_tree.bind("<<TreeviewSelect>>", lambda _e: self._refresh_vm_console())

        ctl = tk.Frame(p, bg=T.BG_CARD, padx=8, pady=6, highlightthickness=1, highlightbackground=T.BORDER)
        ctl.pack(fill="x", pady=(0, 6))
        for lbl, act in [("Start", "start"), ("Pause", "pause"), ("Resume", "resume"), ("Stop", "stop"), ("Takeover", "takeover"), ("Return", "return_control")]:
            self._btn(ctl, lbl, lambda a=act: self._on_vm_action(a), padx=7, pady=2).pack(side="left", padx=(0, 4))
        self._btn(ctl, "Snap", self._on_vm_snapshot, padx=7, pady=2).pack(side="left", padx=(6, 4))
        self._btn(ctl, "Restore", self._on_vm_restore, padx=7, pady=2).pack(side="left", padx=(0, 4))
        self._btn(ctl, "Egress", self._on_vm_toggle_net, padx=7, pady=2).pack(side="right")

        cmd_row = tk.Frame(p, bg=T.BG_BASE)
        cmd_row.pack(fill="x", pady=(0, 6))
        self.vm_cmd_entry = tk.Entry(cmd_row, bg=T.BG_INPUT, fg=T.FG_PRIMARY, insertbackground=T.ACCENT, relief="flat", font=self.fonts.body, highlightthickness=1, highlightbackground=T.BORDER)
        self.vm_cmd_entry.insert(0, "python -c \"print('hello from isolated workspace')\"")
        self.vm_cmd_entry.pack(side="left", fill="x", expand=True, padx=(0, 6), ipady=4)
        self._btn(cmd_row, "Run", self._on_vm_exec, kind="primary").pack(side="right")

        panes = tk.Frame(p, bg=T.BG_BASE)
        panes.pack(fill="both", expand=True)
        panes.columnconfigure(0, weight=1, uniform="vm_half")
        panes.columnconfigure(1, weight=1, uniform="vm_half")
        panes.rowconfigure(0, weight=1)
        lf = tk.Frame(panes, bg=T.BG_BASE); lf.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        rf = tk.Frame(panes, bg=T.BG_BASE); rf.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        tk.Label(lf, text="Host Probe & Blockers", bg=T.BG_BASE, fg=T.FG_MUTED, font=self.fonts.micro_bold, anchor="w").pack(fill="x")
        self.vm_caps_text = self._textbox(lf, height=9, readonly=True)
        self.vm_caps_text.pack(fill="both", expand=True)
        tk.Label(rf, text="Console / Logs", bg=T.BG_BASE, fg=T.FG_MUTED, font=self.fonts.micro_bold, anchor="w").pack(fill="x")
        self.vm_console_text = self._textbox(rf, height=9, readonly=True)
        self.vm_console_text.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 7. Finalizer
    def _build_finalizer_panel(self) -> None:
        p = self._new_panel("finalizer", "Workspace / Agents / Finalizer", "Finalizer & Diff", "Disjoint conflict checks, real test gates, unified diff, and safe worker/* branch commits.")
        bar = tk.Frame(p, bg=T.BG_CARD, padx=12, pady=8, highlightthickness=1, highlightbackground=T.BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.fin_gate_lbl = tk.Label(bar, text="Gate: NOT RUN", bg=T.BG_CARD, fg=T.WARNING, font=self.fonts.body_bold)
        self.fin_gate_lbl.pack(side="left")
        self.btn_commit_worker = self._btn(bar, "Commit worker/* Branch", self._on_commit_worker, kind="success")
        self.btn_commit_worker.pack(side="right")
        self.btn_run_finalizer = self._btn(bar, "Run Finalizer", self._on_run_finalizer, kind="primary")
        self.btn_run_finalizer.pack(side="right", padx=(0, 6))

        tk.Label(p, text="⚠ Protected main: direct merge to main/master is BLOCKED without review + owner authorization + rollback plan.", bg=T.WARNING_BG, fg=T.WARNING, font=self.fonts.micro_bold, padx=10, pady=5, anchor="w", highlightthickness=1, highlightbackground=T.WARNING_BORDER).pack(fill="x", pady=(0, 8))
        self.fin_summary = self._textbox(p, height=8, readonly=True)
        self.fin_summary.pack(fill="x", pady=(0, 8))
        tk.Label(p, text="Unified Diff", bg=T.BG_BASE, fg=T.FG_MUTED, font=self.fonts.micro_bold, anchor="w").pack(fill="x")
        self.fin_diff = self._textbox(p, height=11, readonly=True)
        self.fin_diff.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 8. Knowledge / CCE
    def _build_cce_panel(self) -> None:
        p = self._new_panel("cce", "Workspace / Knowledge", "Knowledge & CCE", "Continuous Context Engine: decisions, SHA-256 checkpoints, symbol retrieval & backup verify.")
        bar = tk.Frame(p, bg=T.BG_CARD, padx=10, pady=8, highlightthickness=1, highlightbackground=T.BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.cce_query = tk.Entry(bar, bg=T.BG_INPUT, fg=T.FG_PRIMARY, insertbackground=T.ACCENT, relief="flat", font=self.fonts.body, highlightthickness=1, highlightbackground=T.BORDER)
        self.cce_query.pack(side="left", fill="x", expand=True, padx=(0, 6), ipady=4)
        self.btn_cce_search = self._btn(bar, "Search", self._on_cce_search, kind="primary")
        self.btn_cce_search.pack(side="left", padx=(0, 6))
        self.btn_backup_verify = self._btn(bar, "Verify Backup", self._on_verify_backup)
        self.btn_backup_verify.pack(side="left", padx=(0, 6))
        self._btn(bar, "Explorer →", lambda: self.show_panel("explorer")).pack(side="left")

        panes = tk.Frame(p, bg=T.BG_BASE); panes.pack(fill="both", expand=True)
        panes.columnconfigure(0, weight=1, uniform="cce_half")
        panes.columnconfigure(1, weight=1, uniform="cce_half")
        panes.rowconfigure(0, weight=1)
        lf = tk.Frame(panes, bg=T.BG_BASE); lf.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        rf = tk.Frame(panes, bg=T.BG_BASE); rf.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        tk.Label(lf, text="Checkpoints (SHA-256)", bg=T.BG_BASE, fg=T.FG_MUTED, font=self.fonts.micro_bold, anchor="w").pack(fill="x")
        self.cce_checkpoints = self._textbox(lf, height=10, readonly=True)
        self.cce_checkpoints.pack(fill="both", expand=True, pady=(0, 6))
        tk.Label(lf, text="Retrieval Results", bg=T.BG_BASE, fg=T.FG_MUTED, font=self.fonts.micro_bold, anchor="w").pack(fill="x")
        self.cce_results = self._textbox(lf, height=8, readonly=True)
        self.cce_results.pack(fill="both", expand=True)
        tk.Label(rf, text="Decision Ledger", bg=T.BG_BASE, fg=T.FG_MUTED, font=self.fonts.micro_bold, anchor="w").pack(fill="x")
        self.cce_decisions = self._textbox(rf, height=18, readonly=True)
        self.cce_decisions.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 9. Explorer & Artifacts
    def _build_explorer_panel(self) -> None:
        p = self._new_panel("explorer", "Workspace / Knowledge / Explorer", "Explorer & Artifacts", "Secret-safe file tree (.env/.pem/.key blocked) and SHA-256 registered artifacts.")
        top = tk.Frame(p, bg=T.BG_BASE); top.pack(fill="both", expand=True, pady=(0, 8))
        lf = tk.Frame(top, bg=T.BG_CARD, width=250, padx=8, pady=8, highlightthickness=1, highlightbackground=T.BORDER)
        lf.pack(side="left", fill="y", padx=(0, 8)); lf.pack_propagate(False)
        self.file_listbox = tk.Listbox(lf, bg=T.BG_INPUT, fg=T.FG_PRIMARY, selectbackground=T.BG_SELECTED, selectforeground=T.ACCENT_BRIGHT, relief="flat", font=self.fonts.small, highlightthickness=0)
        self.file_listbox.pack(fill="both", expand=True)
        self.file_listbox.bind("<<ListboxSelect>>", self._on_file_selected)
        self._btn(lf, "Refresh", self._refresh_explorer).pack(fill="x", pady=(6, 0))
        self.explorer_view = self._textbox(top, height=13, readonly=True)
        self.explorer_view.pack(side="left", fill="both", expand=True)

        cols = ("artifact_id", "name", "version", "bytes", "sha256", "created_at")
        self.artifacts_tree = ttk.Treeview(p, columns=cols, show="headings", height=6)
        for c, w in [("artifact_id", 95), ("name", 200), ("version", 60), ("bytes", 70), ("sha256", 220), ("created_at", 145)]:
            self.artifacts_tree.heading(c, text=c.upper())
            self.artifacts_tree.column(c, width=w, anchor="w")
        self.artifacts_tree.pack(fill="x")

    # ------------------------------------------------------------------ 10. Resources
    def _build_resources_panel(self) -> None:
        p = self._new_panel("resources", "Workspace / Local resources", "Local Resource Monitor", "Live Baymax CPU, RAM, Disk, and RTX 4050 VRAM telemetry with owner reserve enforcement.")
        bar = tk.Frame(p, bg=T.BG_CARD, padx=12, pady=8, highlightthickness=1, highlightbackground=T.BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.res_sampled_lbl = tk.Label(bar, text="Not sampled yet", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small)
        self.res_sampled_lbl.pack(side="left")
        self.btn_res_refresh = self._btn(bar, "Refresh Probe", self._refresh_resources_async, kind="primary")
        self.btn_res_refresh.pack(side="right")
        self.res_warning_lbl = tk.Label(p, text="", bg=T.BG_BASE, fg=T.WARNING, font=self.fonts.small_bold, anchor="w", wraplength=820, justify="left")
        self.res_warning_lbl.pack(fill="x", pady=(0, 6))
        self.res_text = self._textbox(p, height=18, readonly=True)
        self.res_text.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 11. Approvals & Audit
    def _build_approvals_panel(self) -> None:
        p = self._new_panel("approvals", "Workspace / Approvals", "Approvals & Audit Trail", "Explicit approval queue and tamper-evident SHA-256 hash-chained audit log.")
        ab = tk.Frame(p, bg=T.BG_CARD, padx=10, pady=7, highlightthickness=1, highlightbackground=T.BORDER)
        ab.pack(fill="x", pady=(0, 6))
        tk.Label(ab, text="Approval Queue", bg=T.BG_CARD, fg=T.ACCENT, font=self.fonts.small_bold).pack(side="left")
        self.btn_deny_ap = self._btn(ab, "Deny", lambda: self._on_resolve_approval(False), kind="danger")
        self.btn_deny_ap.pack(side="right")
        self.btn_allow_ap = self._btn(ab, "Approve", lambda: self._on_resolve_approval(True), kind="success")
        self.btn_allow_ap.pack(side="right", padx=(0, 6))

        ap_cols = ("approval_id", "action", "status", "summary", "created_at")
        self.approvals_tree = ttk.Treeview(p, columns=ap_cols, show="headings", height=5)
        for c, w in [("approval_id", 105), ("action", 120), ("status", 95), ("summary", 350), ("created_at", 145)]:
            self.approvals_tree.heading(c, text=c.upper())
            self.approvals_tree.column(c, width=w, anchor="w")
        self.approvals_tree.pack(fill="x", pady=(0, 8))

        aub = tk.Frame(p, bg=T.BG_CARD, padx=10, pady=7, highlightthickness=1, highlightbackground=T.BORDER)
        aub.pack(fill="x", pady=(0, 6))
        self.audit_verify_lbl = tk.Label(aub, text="Audit Hash Chain: click Verify", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small_bold)
        self.audit_verify_lbl.pack(side="left")
        self.btn_verify_audit = self._btn(aub, "Verify Hash Chain", self._on_verify_audit, kind="primary")
        self.btn_verify_audit.pack(side="right")

        au_cols = ("seq", "actor", "action", "detail", "event_hash")
        self.audit_tree = ttk.Treeview(p, columns=au_cols, show="headings", height=11)
        for c, w in [("seq", 50), ("actor", 100), ("action", 155), ("detail", 320), ("event_hash", 170)]:
            self.audit_tree.heading(c, text=c.upper())
            self.audit_tree.column(c, width=w, anchor="w")
        self.audit_tree.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 12. Team / Mesh (SIMULATION)
    def _build_team_panel(self) -> None:
        p = self._new_panel("team", "Workspace / Team & Mesh", "Team / Mesh (Simulation)", "Local simulation of team invites, separate device opt-in consent, and multi-node scheduling.")
        tk.Label(p, text="⚠ SIMULATION ONLY — NO REMOTE COMPUTE CONNECTED.", bg=T.WARNING_BG, fg=T.WARNING, font=self.fonts.small_bold, padx=10, pady=6, anchor="w", highlightthickness=1, highlightbackground=T.WARNING_BORDER).pack(fill="x", pady=(0, 8))
        bar = tk.Frame(p, bg=T.BG_CARD, padx=10, pady=7, highlightthickness=1, highlightbackground=T.BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.btn_sim_team = self._btn(bar, "Create Sim Team", self._on_sim_create_team, kind="primary"); self.btn_sim_team.pack(side="left", padx=(0, 5))
        self.btn_sim_member = self._btn(bar, "Sim Invite + Join", self._on_sim_add_member); self.btn_sim_member.pack(side="left", padx=(0, 5))
        self.btn_sim_consent = self._btn(bar, "Toggle Consent", self._on_sim_toggle_consent); self.btn_sim_consent.pack(side="left", padx=(0, 5))
        self.btn_sim_revoke = self._btn(bar, "Revoke", self._on_sim_revoke, kind="danger"); self.btn_sim_revoke.pack(side="left")

        cols = ("node_id", "cpu_cores", "avail_ram_mib", "usable_ram_mib", "vram_free_mib", "locality", "online")
        self.cluster_tree = ttk.Treeview(p, columns=cols, show="headings", height=6)
        for c, w in [("node_id", 145), ("cpu_cores", 75), ("avail_ram_mib", 105), ("usable_ram_mib", 110), ("vram_free_mib", 105), ("locality", 80), ("online", 70)]:
            self.cluster_tree.heading(c, text=c.upper())
            self.cluster_tree.column(c, width=w, anchor="w")
        self.cluster_tree.pack(fill="x", pady=(0, 8))
        self.team_text = self._textbox(p, height=11, readonly=True)
        self.team_text.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 13. Governance
    def _build_governance_panel(self) -> None:
        p = self._new_panel("governance", "Workspace / Governance", ".brain Governance", "Live counts from .brain/GOVERNANCE-MODE.json, REVIEW-QUEUE.json & FINALIZED.json.")
        self.gov_banner = tk.Label(p, text="⛔ RELEASE BLOCKED — Provisional solo development mode (ADR-0008). No unreviewed phase is final PASS.", bg=T.DANGER_BG, fg=T.DANGER, font=self.fonts.small_bold, padx=10, pady=6, anchor="w", highlightthickness=1, highlightbackground=T.DANGER_BORDER)
        self.gov_banner.pack(fill="x", pady=(0, 8))
        self.gov_summary_lbl = tk.Label(p, text="", bg=T.BG_BASE, fg=T.ACCENT, font=self.fonts.small_bold, anchor="w", justify="left", wraplength=820)
        self.gov_summary_lbl.pack(fill="x", pady=(0, 8))
        cols = ("batch", "phase", "state", "hard_gate", "title")
        self.gov_tree = ttk.Treeview(p, columns=cols, show="headings", height=16)
        for c, w in [("batch", 205), ("phase", 65), ("state", 185), ("hard_gate", 80), ("title", 310)]:
            self.gov_tree.heading(c, text=c.upper())
            self.gov_tree.column(c, width=w, anchor="w")
        self.gov_tree.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 14. Settings & Providers (3-tab)
    def _build_settings_panel(self) -> None:
        p = self._new_panel("settings", "Workspace / Settings", "Settings & Providers", f"Secrets stored ONLY in {self.service.secret_vault.backend_name} (opaque refs only).")
        self.settings_tabs = ttk.Notebook(p)
        self.settings_tabs.pack(fill="both", expand=True)

        # Tab 1: Model Providers & API Keys
        t_prov = tk.Frame(self.settings_tabs, bg=T.BG_BASE, padx=8, pady=8)
        self.settings_tabs.add(t_prov, text="Model Providers")
        cols = ("profile_id", "name", "type", "model_id", "has_key", "enabled", "cap_usd")
        self.prov_tree = ttk.Treeview(t_prov, columns=cols, show="headings", height=5)
        for c, w in [("profile_id", 125), ("name", 130), ("type", 75), ("model_id", 180), ("has_key", 70), ("enabled", 65), ("cap_usd", 65)]:
            self.prov_tree.heading(c, text=c.upper())
            self.prov_tree.column(c, width=w, anchor="w")
        self.prov_tree.pack(fill="x", pady=(0, 8))
        self.prov_tree.bind("<<TreeviewSelect>>", self._on_prov_selected)

        form = self._card(t_prov, "Provider Profile (masked key stored in OS vault)")
        self.pv_type = tk.StringVar(value="openai")
        self.pv_name = tk.StringVar(value="OpenAI Primary")
        self.pv_endpoint = tk.StringVar(value=PROVIDER_TEMPLATES["openai"]["default_endpoint"])
        self.pv_model = tk.StringVar(value=PROVIDER_TEMPLATES["openai"]["models"][0])
        self.pv_auth = tk.StringVar(value="bearer")
        self.pv_key = tk.StringVar(value="")
        self.pv_timeout = tk.StringVar(value="20")
        self.pv_rpm = tk.StringVar(value="30")
        self.pv_cap = tk.StringVar(value="1.00")
        self.pv_enabled = tk.BooleanVar(value=True)
        self.pv_private = tk.BooleanVar(value=False)

        g = tk.Frame(form, bg=T.BG_CARD); g.pack(fill="x")
        tk.Label(g, text="Provider:", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small).grid(row=0, column=0, sticky="w", pady=2)
        pv_cb = ttk.Combobox(g, textvariable=self.pv_type, values=list(PROVIDER_TEMPLATES.keys()), state="readonly", width=15)
        pv_cb.grid(row=0, column=1, sticky="w", padx=(6, 12))
        pv_cb.bind("<<ComboboxSelected>>", self._on_pv_type_changed)
        tk.Label(g, text="Name:", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small).grid(row=0, column=2, sticky="w")
        tk.Entry(g, textvariable=self.pv_name, bg=T.BG_INPUT, fg=T.FG_PRIMARY, relief="flat", width=18, font=self.fonts.small, highlightthickness=1, highlightbackground=T.BORDER).grid(row=0, column=3, sticky="w", padx=(6, 12))
        tk.Label(g, text="Auth:", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small).grid(row=0, column=4, sticky="w")
        ttk.Combobox(g, textvariable=self.pv_auth, values=["bearer", "x-api-key", "x-goog-api-key", "none"], state="readonly", width=13).grid(row=0, column=5, sticky="w", padx=6)

        tk.Label(g, text="Endpoint:", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small).grid(row=1, column=0, sticky="w", pady=4)
        tk.Entry(g, textvariable=self.pv_endpoint, bg=T.BG_INPUT, fg=T.FG_PRIMARY, relief="flat", width=40, font=self.fonts.small, highlightthickness=1, highlightbackground=T.BORDER).grid(row=1, column=1, columnspan=3, sticky="w", padx=(6, 12))
        tk.Label(g, text="Model:", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small).grid(row=1, column=4, sticky="w")
        self.pv_model_cb = ttk.Combobox(g, textvariable=self.pv_model, values=PROVIDER_TEMPLATES["openai"]["models"], width=22)
        self.pv_model_cb.grid(row=1, column=5, sticky="w", padx=6)

        tk.Label(g, text="API Key:", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small).grid(row=2, column=0, sticky="w", pady=4)
        tk.Entry(g, textvariable=self.pv_key, show="•", bg=T.BG_INPUT, fg=T.FG_PRIMARY, relief="flat", width=32, font=self.fonts.small, highlightthickness=1, highlightbackground=T.BORDER).grid(row=2, column=1, columnspan=2, sticky="w", padx=(6, 12))
        tk.Label(g, text="Timeout/RPM/$Cap:", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small).grid(row=2, column=3, sticky="e")
        rc = tk.Frame(g, bg=T.BG_CARD); rc.grid(row=2, column=4, columnspan=2, sticky="w", padx=6)
        tk.Entry(rc, textvariable=self.pv_timeout, bg=T.BG_INPUT, fg=T.FG_PRIMARY, relief="flat", width=4, font=self.fonts.small).pack(side="left")
        tk.Label(rc, text="s / ", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.micro).pack(side="left")
        tk.Entry(rc, textvariable=self.pv_rpm, bg=T.BG_INPUT, fg=T.FG_PRIMARY, relief="flat", width=4, font=self.fonts.small).pack(side="left")
        tk.Label(rc, text=" / $", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.micro).pack(side="left")
        tk.Entry(rc, textvariable=self.pv_cap, bg=T.BG_INPUT, fg=T.FG_PRIMARY, relief="flat", width=6, font=self.fonts.small).pack(side="left")

        ck = tk.Frame(g, bg=T.BG_CARD); ck.grid(row=3, column=0, columnspan=4, sticky="w", pady=(2, 0))
        tk.Checkbutton(ck, text="Enabled", variable=self.pv_enabled, bg=T.BG_CARD, fg=T.FG_PRIMARY, selectcolor=T.BG_INPUT, font=self.fonts.small, activebackground=T.BG_CARD, activeforeground=T.FG_PRIMARY).pack(side="left", padx=(0, 12))
        tk.Checkbutton(ck, text="Allow Private Context", variable=self.pv_private, bg=T.BG_CARD, fg=T.WARNING, selectcolor=T.BG_INPUT, font=self.fonts.small, activebackground=T.BG_CARD, activeforeground=T.WARNING).pack(side="left")

        br = tk.Frame(form, bg=T.BG_CARD); br.pack(fill="x", pady=(8, 0))
        self.btn_pv_save = self._btn(br, "Save Profile + Key", self._on_save_provider, kind="primary"); self.btn_pv_save.pack(side="left", padx=(0, 5))
        self.btn_pv_new = self._btn(br, "New", self._on_new_provider); self.btn_pv_new.pack(side="left", padx=(0, 5))
        self.btn_pv_test = self._btn(br, "Test Connection (may bill)", self._on_test_provider, kind="success"); self.btn_pv_test.pack(side="left", padx=(0, 5))
        self.btn_pv_ollama = self._btn(br, "Scan Ollama", self._on_scan_ollama); self.btn_pv_ollama.pack(side="left")
        self._btn(br, "Delete Key", self._on_delete_provider_key).pack(side="right")
        self._btn(br, "Delete", self._on_delete_provider_profile, kind="danger").pack(side="right", padx=(0, 5))

        self.pv_test_out = self._textbox(t_prov, height=5, readonly=True)
        self.pv_test_out.pack(fill="both", expand=True)

        # Tab 2: Role Routing
        t_route = tk.Frame(self.settings_tabs, bg=T.BG_BASE, padx=8, pady=8)
        self.settings_tabs.add(t_route, text="Role Routing & Budgets")
        rcard = self._card(t_route, "Separate Provider Assignment Per Role")
        self._role_primary_vars: dict[str, tk.StringVar] = {}
        self._role_fallback_vars: dict[str, tk.StringVar] = {}
        self._role_combos: dict[str, tuple[ttk.Combobox, ttk.Combobox]] = {}
        rg = tk.Frame(rcard, bg=T.BG_CARD); rg.pack(fill="x")
        for idx, role in enumerate(ROLES):
            tk.Label(rg, text=role.upper(), bg=T.BG_CARD, fg=T.FG_PRIMARY, font=self.fonts.small_bold).grid(row=idx, column=0, sticky="w", padx=(0, 10), pady=2)
            pv, fv = tk.StringVar(), tk.StringVar()
            pcb = ttk.Combobox(rg, textvariable=pv, state="readonly", width=30)
            fcb = ttk.Combobox(rg, textvariable=fv, state="readonly", width=28)
            pcb.grid(row=idx, column=1, sticky="w", padx=(0, 10), pady=2)
            fcb.grid(row=idx, column=2, sticky="w", pady=2)
            self._role_primary_vars[role] = pv
            self._role_fallback_vars[role] = fv
            self._role_combos[role] = (pcb, fcb)
        self._btn(rcard, "Save Routing", self._on_save_role_routing, kind="primary").pack(anchor="w", pady=(8, 0))

        rcols = ("role", "primary", "calls", "live", "fixture", "errors", "tokens", "cost_usd", "last_mode", "lat_ms")
        self.route_tree = ttk.Treeview(t_route, columns=rcols, show="headings", height=8)
        for c, w in [("role", 110), ("primary", 220), ("calls", 48), ("live", 42), ("fixture", 55), ("errors", 50), ("tokens", 58), ("cost_usd", 72), ("last_mode", 75), ("lat_ms", 62)]:
            self.route_tree.heading(c, text=c.upper())
            self.route_tree.column(c, width=w, anchor="w")
        self.route_tree.pack(fill="both", expand=True)

        # Tab 3: General & Help
        t_gen = tk.Frame(self.settings_tabs, bg=T.BG_BASE, padx=8, pady=8)
        self.settings_tabs.add(t_gen, text="General & Help")
        card = self._card(t_gen, "Owner Reserves & Offline Policy")
        grid = tk.Frame(card, bg=T.BG_CARD); grid.pack(fill="x")
        self.ram_res_var = tk.StringVar(value=str(self.service.settings.owner_ram_reserve_mib))
        self.disk_res_var = tk.StringVar(value=str(self.service.settings.owner_disk_reserve_gb))
        self.font_scale_var = tk.StringVar(value=str(self.service.settings.font_scale))
        self.reduced_motion_var = tk.BooleanVar(value=self.service.settings.reduced_motion)
        tk.Label(grid, text="RAM Reserve (MiB):", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small).grid(row=0, column=0, sticky="w", pady=2)
        tk.Entry(grid, textvariable=self.ram_res_var, bg=T.BG_INPUT, fg=T.FG_PRIMARY, relief="flat", width=10, font=self.fonts.small).grid(row=0, column=1, sticky="w", padx=(6, 16))
        tk.Label(grid, text="Disk Reserve (GB):", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small).grid(row=0, column=2, sticky="w")
        tk.Entry(grid, textvariable=self.disk_res_var, bg=T.BG_INPUT, fg=T.FG_PRIMARY, relief="flat", width=10, font=self.fonts.small).grid(row=0, column=3, sticky="w", padx=6)
        tk.Label(grid, text="Font Scale:", bg=T.BG_CARD, fg=T.FG_MUTED, font=self.fonts.small).grid(row=1, column=0, sticky="w", pady=3)
        tk.Entry(grid, textvariable=self.font_scale_var, bg=T.BG_INPUT, fg=T.FG_PRIMARY, relief="flat", width=10, font=self.fonts.small).grid(row=1, column=1, sticky="w", padx=(6, 16))
        tk.Checkbutton(grid, text="Offline Mode (blocks remote API calls)", variable=self.offline_var, bg=T.BG_CARD, fg=T.FG_PRIMARY, selectcolor=T.BG_INPUT, font=self.fonts.small, activebackground=T.BG_CARD, activeforeground=T.FG_PRIMARY, command=self._on_toggle_offline).grid(row=1, column=2, columnspan=2, sticky="w")
        self._btn(card, "Save Settings", self._on_save_settings, kind="primary").pack(anchor="w", pady=(8, 0))

        card2 = self._card(t_gen, "Adapter, Vault & Security Status")
        self.adapters_text = self._textbox(card2, height=11, readonly=True)
        self.adapters_text.pack(fill="x")

    # ------------------------------------------------------------------ navigation & layout controls
    def show_panel(self, key: str, push_history: bool = True) -> None:
        if key not in self.panels:
            return
        for k, frame in self.panels.items():
            if k == key:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        # Highlight matching sidebar nav item with purple tint + border
        highlight_key = {
            "planner": "planner", "orchestrator": "agents", "workers": "agents",
            "finalizer": "agents", "explorer": "cce", "resources": "chat",
        }.get(key, key)
        for k, row in self.nav_buttons.items():
            if k == highlight_key:
                row.configure(bg=T.BG_SELECTED, highlightbackground=T.BORDER_ACCENT)
                self.nav_labels[k].configure(bg=T.BG_SELECTED, fg=T.ACCENT_BRIGHT, font=self.fonts.small_bold)
            else:
                row.configure(bg=T.BG_SIDEBAR, highlightbackground=T.BG_SIDEBAR)
                self.nav_labels[k].configure(bg=T.BG_SIDEBAR, fg=T.FG_SECONDARY, font=self.fonts.small)

        if push_history and (not self._nav_history or self._nav_history[self._nav_idx] != key):
            self._nav_history = self._nav_history[: self._nav_idx + 1]
            self._nav_history.append(key)
            self._nav_idx = len(self._nav_history) - 1

        self.active_panel = key
        self._refresh_panel(key)

    def _go_back(self) -> None:
        if self._nav_idx > 0:
            self._nav_idx -= 1
            self.show_panel(self._nav_history[self._nav_idx], push_history=False)

    def _go_forward(self) -> None:
        if self._nav_idx + 1 < len(self._nav_history):
            self._nav_idx += 1
            self.show_panel(self._nav_history[self._nav_idx], push_history=False)

    def _toggle_sidebar(self) -> None:
        self._sidebar_collapsed = not self._sidebar_collapsed
        if self._sidebar_collapsed:
            self.sidebar.pack_forget()
        else:
            self.sidebar.pack(side="left", fill="y", before=self.sidebar.master.winfo_children()[1])

    def _toggle_inspector(self) -> None:
        self._inspector_visible = not self._inspector_visible
        if self._inspector_visible:
            self.inspector.pack(side="right", fill="y", before=self.content)
        else:
            self.inspector.pack_forget()

    def _open_command_palette(self) -> None:
        cmds: list[tuple[str, str, Callable[[], Any]]] = [
            ("+ New disposable demo project", "Project", self._on_create_demo),
            ("Open local folder…", "Project", self._on_open_folder),
            ("Go to Workspace / Chat", "View", lambda: self.show_panel("chat")),
            ("Go to Agents Hub", "View", lambda: self.show_panel("agents")),
            ("Go to Master Planner / Tasks", "View", lambda: self.show_panel("planner")),
            ("Go to Orchestrator & Queue", "View", lambda: self.show_panel("orchestrator")),
            ("Go to Workers & Build Logs", "View", lambda: self.show_panel("workers")),
            ("Go to Virtual Computers", "View", lambda: self.show_panel("vms")),
            ("Go to Finalizer & Diff", "View", lambda: self.show_panel("finalizer")),
            ("Go to Knowledge / CCE", "View", lambda: self.show_panel("cce")),
            ("Go to Explorer & Artifacts", "View", lambda: self.show_panel("explorer")),
            ("Go to Local Resource Monitor", "View", lambda: self.show_panel("resources")),
            ("Go to Approvals & Audit", "View", lambda: self.show_panel("approvals")),
            ("Go to Team / Mesh (Sim)", "View", lambda: self.show_panel("team")),
            ("Go to .brain Governance", "View", lambda: self.show_panel("governance")),
            ("Go to Settings & Providers", "View", lambda: self.show_panel("settings")),
            ("Create Plan from prompt", "Action", self._on_create_plan),
            ("Probe VM Capabilities", "Action", self._on_vm_probe),
            ("EMERGENCY STOP", "Safety", self._on_emergency_stop),
        ]
        CommandPaletteDialog(self.root, self.fonts, cmds)

    def _push_toast(self, kind: str, title: str, detail: str) -> None:
        self._toasts.insert(0, {"kind": kind, "title": title, "detail": detail})
        self._toasts = self._toasts[:2]
        self._render_toasts()

    def _render_toasts(self) -> None:
        for w in self.toast_frame.winfo_children():
            w.destroy()
        pal = {
            "success": (T.SUCCESS_BG, T.SUCCESS, T.SUCCESS_BORDER, "✓"),
            "warning": (T.WARNING_BG, T.WARNING, T.WARNING_BORDER, "⚠"),
            "danger": (T.DANGER_BG, T.DANGER, T.DANGER_BORDER, "!"),
            "info": (T.INFO_BG, T.ACCENT_BRIGHT, T.INFO_BORDER, "i"),
        }
        for idx, t in enumerate(self._toasts):
            bg, fg, bd, icon = pal.get(t["kind"], pal["info"])
            card = tk.Frame(self.toast_frame, bg=bg, padx=9, pady=7, highlightthickness=1, highlightbackground=bd)
            card.pack(fill="x", pady=(0, 5))
            top = tk.Frame(card, bg=bg); top.pack(fill="x")
            tk.Label(top, text=f"{icon} {t['title']}", bg=bg, fg=fg, font=self.fonts.micro_bold).pack(side="left")
            x_btn = tk.Label(top, text="×", bg=bg, fg=T.FG_MUTED, font=self.fonts.small, cursor="hand2")
            x_btn.pack(side="right")
            x_btn.bind("<Button-1>", lambda _e, i=idx: (self._toasts.pop(i), self._render_toasts()))
            tk.Label(card, text=t["detail"], bg=bg, fg=T.FG_SECONDARY, font=self.fonts.micro, anchor="w", justify="left", wraplength=240).pack(fill="x", pady=(2, 0))

    def _set_activity_filter(self, f_name: str) -> None:
        self._activity_filter = f_name
        for name, b in self._act_pill_btns.items():
            if name == f_name:
                b.configure(bg=T.GRAD_START, fg=T.FG_ON_ACCENT)
            else:
                b.configure(bg=T.BG_ELEVATED, fg=T.FG_SECONDARY)
        self._refresh_activity_timeline()

    def _set_status(self, msg: str, color: str = T.FG_SECONDARY) -> None:
        self.status_var.set(msg)
        self.status_lbl.configure(fg=color)

    # ------------------------------------------------------------------ refresh helpers
    def refresh_all(self) -> None:
        self._refresh_header()
        self._refresh_sidebar_projects()
        self._refresh_sidebar_badges()
        self._refresh_activity_timeline()
        self._refresh_panel(self.active_panel)

    def _refresh_header(self) -> None:
        projects = self.service.list_projects()
        self._project_map = {f"{p['name']} ({p['branch']})": p["project_id"] for p in projects}
        active = self.service.get_active_project()
        if active:
            self.project_var.set(f"{active['name']} ({active['branch']})")
            self.branch_var.set(f"branch: {active['branch']}")
            self.chat_breadcrumb.configure(text=f"Workspace / {active['name']}")
            self.chat_title.configure(text=active["name"])
            self.chat_subtitle.configure(text=f"Branch {active['branch']} · {'disposable fixture workspace' if active['is_disposable'] else 'local project'}")
        else:
            self.project_var.set("(No project)")
            self.branch_var.set("branch: (none)")
            self.chat_breadcrumb.configure(text="Workspace / Getting Started")
            self.chat_title.configure(text="Operyn Elite")
            self.chat_subtitle.configure(text="Create a disposable demo project or open a local folder to start.")

        models = self.service.get_model_catalog()
        self._model_map = {m["label"]: m["id"] for m in models}
        self.model_combo["values"] = list(self._model_map.keys())
        active_m = self.service.get_active_model()
        self.model_var.set(active_m["label"])

        if self.service.emergency_stopped:
            self.badge_var.set("⛔ EMERGENCY HALTED")
            self.badge_lbl.configure(bg=T.DANGER_BG, fg=T.DANGER, highlightbackground=T.DANGER_BORDER)
        elif active_m["status"] in {"LIVE", "LIVE_LOCAL"}:
            self.badge_var.set(f"● Live provider · {active_m['status']}")
            self.badge_lbl.configure(bg=T.SUCCESS_BG, fg=T.SUCCESS, highlightbackground=T.SUCCESS_BORDER)
        elif active_m["status"] == "FIXTURE":
            mode = "offline" if self.service.offline_mode else "local"
            self.badge_var.set(f"● Local workspace · FIXTURE ({mode})")
            self.badge_lbl.configure(bg=T.BG_SURFACE, fg=T.SUCCESS, highlightbackground=T.BORDER_STRONG)
        else:
            self.badge_var.set(f"● {active_m['status']}")
            self.badge_lbl.configure(bg=T.BG_SURFACE, fg=T.FG_SECONDARY, highlightbackground=T.BORDER_STRONG)

        m = self.service.meter
        self.meter_var.set(f"{m.prompt_tokens + m.completion_tokens} tok · ${m.est_cost_usd:.4f}")

    def _refresh_sidebar_projects(self) -> None:
        for w in self._proj_row_widgets:
            w.destroy()
        self._proj_row_widgets.clear()
        projects = self.service.list_projects()[:5]
        active_id = self.service.active_project_id
        if not projects:
            lbl = tk.Label(self.proj_list_frame, text="  No projects yet", bg=T.BG_SIDEBAR, fg=T.FG_DIM, font=self.fonts.micro, anchor="w")
            lbl.pack(fill="x", pady=2)
            self._proj_row_widgets.append(lbl)
            return
        for pr in projects:
            is_act = pr["project_id"] == active_id
            row = tk.Frame(
                self.proj_list_frame,
                bg=T.BG_SELECTED if is_act else T.BG_SIDEBAR,
                padx=8, pady=4, highlightthickness=1,
                highlightbackground=T.BORDER_ACCENT if is_act else T.BG_SIDEBAR,
                cursor="hand2",
            )
            row.pack(fill="x", pady=1)
            short = pr["name"][:20] + ("…" if len(pr["name"]) > 20 else "")
            lbl = tk.Label(row, text=f"▢ {short}", bg=row.cget("bg"), fg=T.FG_PRIMARY if is_act else T.FG_SECONDARY, font=self.fonts.small_bold if is_act else self.fonts.small, anchor="w", cursor="hand2")
            lbl.pack(fill="x")
            for w in (row, lbl):
                w.bind("<Button-1>", lambda _e, pid=pr["project_id"]: (self.service.select_project(pid), self.refresh_all()))
            self._proj_row_widgets.append(row)

    def _refresh_sidebar_badges(self) -> None:
        tasks = self.service.list_tasks()
        open_tasks = sum(1 for t in tasks if t["status"] != "DONE")
        self.nav_badges["planner"].configure(text=str(open_tasks) if open_tasks else "", bg=T.BG_ELEVATED if open_tasks else T.BG_SIDEBAR)
        pend = len(self.service.list_approvals(status="PENDING"))
        self.nav_badges["approvals"].configure(text=str(pend) if pend else "", bg=T.INFO_BG if pend else T.BG_SIDEBAR, fg=T.ACCENT_BRIGHT)
        self.nav_badges["team"].configure(text="SIM", bg=T.WARNING_BG, fg=T.WARNING)

    def _refresh_activity_timeline(self) -> None:
        for w in self.activity_frame.winfo_children():
            w.destroy()
        events = self.service.list_audit_events(limit=18)
        filt = self._activity_filter
        shown = 0
        for ev in events:
            act = ev["action"].lower()
            if filt == "Agents" and not any(k in act for k in ("task", "plan", "model", "prompt", "provider", "role")):
                continue
            if filt == "Tasks" and not any(k in act for k in ("task", "plan", "finalizer", "worker", "commit")):
                continue
            if filt == "System" and not any(k in act for k in ("session", "settings", "emergency", "vm_", "backup", "offline")):
                continue
            if shown >= 6:
                break
            shown += 1
            row = tk.Frame(self.activity_frame, bg=T.BG_SIDEBAR)
            row.pack(fill="x", pady=4)
            col = T.SUCCESS if any(k in act for k in ("done", "approved", "verified")) else (T.DANGER if any(k in act for k in ("fail", "error", "stop", "denied")) else T.ACCENT)
            icon = "✓" if col == T.SUCCESS else ("!" if col == T.DANGER else "◉")
            badge = tk.Label(row, text=icon, bg=T.BG_ELEVATED, fg=col, font=self.fonts.micro_bold, width=2, pady=2)
            badge.pack(side="left", anchor="n", padx=(0, 8))
            body = tk.Frame(row, bg=T.BG_SIDEBAR)
            body.pack(side="left", fill="x", expand=True)
            tk.Label(body, text=ev["action"], bg=T.BG_SIDEBAR, fg=T.FG_PRIMARY, font=self.fonts.micro_bold, anchor="w").pack(fill="x")
            tk.Label(body, text=ev["detail"][:62] or ev["actor"], bg=T.BG_SIDEBAR, fg=T.FG_MUTED, font=self.fonts.micro, anchor="w", justify="left", wraplength=215).pack(fill="x")
        if shown == 0:
            tk.Label(self.activity_frame, text="No matching activity yet.", bg=T.BG_SIDEBAR, fg=T.FG_DIM, font=self.fonts.micro, anchor="w").pack(fill="x", pady=8)

    def _refresh_panel(self, key: str) -> None:
        if key == "chat":
            self._refresh_chat()
        elif key == "agents":
            self._refresh_agents()
        elif key == "planner":
            self._refresh_planner()
        elif key == "orchestrator":
            self._refresh_orchestrator()
        elif key == "workers":
            self._refresh_workers()
        elif key == "vms":
            self._refresh_vms()
        elif key == "finalizer":
            self._refresh_finalizer()
        elif key == "cce":
            self._refresh_cce()
        elif key == "explorer":
            self._refresh_explorer()
        elif key == "resources":
            self._refresh_resources_view()
        elif key == "approvals":
            self._refresh_approvals()
        elif key == "team":
            self._refresh_team()
        elif key == "governance":
            self._refresh_governance()
        elif key == "settings":
            self._refresh_settings()

    def _refresh_chat(self) -> None:
        plan = self.service.get_latest_plan()
        tasks = plan["tasks"] if plan else []
        p_status = plan["status"] if plan else "NONE"
        self.dag_canvas.set_plan_state(p_status, tasks)
        if plan:
            kind = "success" if p_status == "APPROVED" else ("warning" if p_status == "AWAITING_APPROVAL" else "danger")
            self.plan_pill.set_status(p_status, kind)
        else:
            self.plan_pill.set_status("Idle", "neutral")
        arts = len(self.service.list_artifacts())
        cps = len(self.service.list_checkpoints())
        self.ev_summary_lbl.configure(text=f"📎 Evidence ({arts} artifacts · {cps} checkpoints)")

        proj = self.service.get_active_project()
        if not proj:
            self._set_text(
                self.chat_transcript,
                "Welcome to Operyn Elite (Local-First Desktop Workbench).\n\n"
                "No project is open yet.\n"
                "1. Click '+ Demo' (under Workspace) or '+ New task' to create an isolated\n"
                "   Git fixture workspace on a worker/* branch.\n"
                "2. Type a prompt below (e.g., 'Fix add bug in calc.py and verify unit tests')\n"
                "   and click ↑ (or Ctrl+Enter).\n"
                "3. Approve the plan → Run All Ready → Finalizer → Safe worker/* commit.\n\n"
                "All data stays local in SQLite WAL. API keys use OS Credential Manager.",
            )
            return
        msgs = self.service.get_messages(proj["project_id"])
        if not msgs:
            self._set_text(
                self.chat_transcript,
                f"Active project: {proj['name']}\nBranch: {proj['branch']}\n\n"
                "Conversation is empty. Ask Operyn anything below (Ctrl+Enter to send).",
            )
            return
        lines = []
        for m in msgs:
            role = "AS  Aditya Sharma" if m["role"] == "user" else f"◉  Operyn ({m['provenance']})"
            lines.append(f"{role}  [#{m['seq']}]\n{m['content']}\n")
        self._set_text(self.chat_transcript, "\n".join(lines))
        self.chat_transcript.see("end")

    def _refresh_agents(self) -> None:
        lines = [f"{r['role'].upper():<14} | {r['primary_label']:<34} | calls={r['calls']} live={r['live_calls']} fix={r['fixture_calls']} err={r['errors']}" for r in self.service.get_role_routing_summary()]
        self._set_text(self.agents_roles_text, "\n".join(lines))

    def _refresh_planner(self) -> None:
        self.planner_tree.delete(*self.planner_tree.get_children())
        plan = self.service.get_latest_plan()
        if not plan:
            self.plan_status_lbl.configure(text="Plan: NONE — create a plan from your prompt", fg=T.FG_MUTED)
            self._set_text(self.planner_detail, "No plan generated for the active project yet.")
            return
        col = T.SUCCESS if plan["status"] == "APPROVED" else (T.DANGER if plan["status"] == "REJECTED" else T.WARNING)
        self.plan_status_lbl.configure(text=f"Plan {plan['plan_id']} — {plan['status']} ({len(plan['waves'])} waves)", fg=col)
        for t in plan["tasks"]:
            self.planner_tree.insert("", "end", values=(t["wave"], t["task_id"], t["title"], t["worker_id"], ", ".join(t["owned_files"]), ", ".join(t["deps"]) or "—", t["status"]))
        detail = [f"Prompt: {plan['prompt']}", f"Provider: {plan['provider']}  |  Spec: {plan['spec'].get('status')}", "", "Acceptance Criteria:"]
        for t in plan["tasks"]:
            detail.append(f"  [{t['task_id']}] {t['acceptance']}")
        self._set_text(self.planner_detail, "\n".join(detail))

    def _refresh_orchestrator(self) -> None:
        self.orch_tree.delete(*self.orch_tree.get_children())
        state = "EMERGENCY_HALTED" if self.service.emergency_stopped else ("PAUSED" if self.service.paused else ("CANCELLED" if self.service.cancelled else "READY"))
        self.orch_state_lbl.configure(text=f"State: {state}", fg=T.DANGER if state in {"EMERGENCY_HALTED", "CANCELLED"} else (T.WARNING if state == "PAUSED" else T.SUCCESS))
        tasks = self.service.list_tasks()
        done = sum(1 for t in tasks if t["status"] == "DONE")
        total = len(tasks)
        pct = int((done / total) * 100) if total else 0
        self.orch_progress["value"] = pct
        self.orch_progress_lbl.configure(text=f"{done} / {total} tasks complete ({pct}%)")
        for t in tasks:
            self.orch_tree.insert("", "end", iid=t["task_id"], values=(t["task_id"], t["wave"], t["worker_id"], t["attempt"], t["status"], t["last_error"] or ""))

    def _refresh_workers(self) -> None:
        self.worker_tree.delete(*self.worker_tree.get_children())
        for t in self.service.list_tasks():
            self.worker_tree.insert("", "end", values=(t["worker_id"], t["task_id"], ", ".join(t["owned_files"]), t["status"], t["updated_at"]))
        logs = self.service.list_build_logs(limit=60)
        if not logs:
            self._set_text(self.worker_logs, "(No build/test logs yet.)")
        else:
            self._set_text(self.worker_logs, "\n".join(f"[{l['created_at']}] [{l['stream']}] {l['task_id'] or 'runner'} (sha256={l['sha256'][:10]})\n{l['content']}\n" for l in logs))
            self.worker_logs.see("end")

    def _refresh_vms(self) -> None:
        caps = self.service._cached_vm_caps
        if caps:
            if caps["kernel_vm_supported"] and caps["kernel_vm_capacity_now"] > 0:
                self.vm_banner.configure(text=f"✓ KERNEL VM READY — Backend: {caps['selected_vm_backend']} | Capacity: {caps['kernel_vm_capacity_now']}", bg=T.SUCCESS_BG, fg=T.SUCCESS, highlightbackground=T.SUCCESS_BORDER)
                self.vc_mini_pill.set_status("Ready", "success")
            else:
                self.vm_banner.configure(
                    text=f"⚠ KERNEL VM UNAVAILABLE — Capacity: 0 | Backend: {caps['selected_vm_backend']} | Disk: {caps['disk_free_gb']} GB (<{caps['owner_disk_reserve_gb']} GB) | RAM: {caps['avail_ram_mib']:.0f} MiB",
                    bg=T.DANGER_BG, fg=T.DANGER, highlightbackground=T.DANGER_BORDER,
                )
                self.vc_mini_pill.set_status("Unavailable", "warning")
            lines = [
                f"OS Edition   : {caps['win_edition']}",
                f"Hypervisor   : {caps['hypervisor_present']} | {caps['wsl_detail']}",
                f"Backends     : {', '.join(caps['available_backends']) or 'NONE'}",
                f"VM Cap Now   : {caps['kernel_vm_capacity_now']}",
                f"GPU Policy   : {caps['gpu_policy']}",
                "", "Blockers:",
            ] + [f"  • {b}" for b in caps["blockers"]]
            self._set_text(self.vm_caps_text, "\n".join(lines))
            self.vc_mini_sub.configure(text=f"● Kernel VM cap: {caps['kernel_vm_capacity_now']}")
            self.vc_mini_hw.configure(text=f"RAM {caps['avail_ram_mib']:.0f} MiB · Disk {caps['disk_free_gb']:.1f} GB")
        else:
            self.vm_banner.configure(text="Click 'Probe' to measure real Baymax virtualization headroom.", bg=T.WARNING_BG, fg=T.WARNING, highlightbackground=T.WARNING_BORDER)
            self._set_text(self.vm_caps_text, "Not probed yet.")

        self.vm_tree.delete(*self.vm_tree.get_children())
        for inst in self.service.list_vm_instances():
            self.vm_tree.insert("", "end", iid=inst["vm_id"], values=(
                inst["vm_id"], inst["name"], inst["mode"], "YES" if inst["kernel_vm_isolated"] else "NO",
                inst["state"], inst["network_mode"], inst["controller"], inst["gpu_mode"],
            ))
        self._refresh_vm_console()

    def _refresh_vm_console(self) -> None:
        sel = self.vm_tree.selection()
        if not sel:
            self._set_text(self.vm_console_text, "(Select a workspace/VM above to view console logs.)")
            return
        inst = self.service.vm_manager.instances.get(sel[0])
        if not inst:
            self._set_text(self.vm_console_text, "(Workspace destroyed or missing.)")
            return
        lines = list(inst.logs)
        if inst.snapshots:
            lines.append("\nSnapshots:")
            for s in inst.snapshots:
                lines.append(f"  • {s['snap_id']} [{s['label']}] files={s['file_count']} sha256={s['digest'][:12]}")
        self._set_text(self.vm_console_text, "\n".join(lines))
        self.vm_console_text.see("end")

    def _refresh_finalizer(self) -> None:
        res, plan, proj = self.service._last_test_result, self.service.get_latest_plan(), self.service.get_active_project()
        if not plan or not proj:
            self.fin_gate_lbl.configure(text="Gate: NO ACTIVE PLAN", fg=T.FG_MUTED)
            self._set_text(self.fin_summary, "Create and run a plan first.")
            self._set_text(self.fin_diff, "(No diff.)")
            return
        tasks_done = all(t["status"] == "DONE" for t in plan["tasks"])
        passed = bool(res and res.get("exit_code") == 0)
        self.fin_gate_lbl.configure(
            text="✓ Gate: READY / PASS" if (passed and tasks_done) else ("! Gate: BLOCKED" if res else "Gate: AWAITING TEST"),
            fg=T.SUCCESS if (passed and tasks_done) else (T.DANGER if res else T.WARNING),
        )
        self._set_text(self.fin_summary, "\n".join([
            f"Project: {proj['name']}  |  Branch: {proj['branch']}",
            f"Plan: {plan['plan_id']} ({plan['status']})  |  Done: {tasks_done}",
            f"Main guard: {self.service.check_protected_main_policy()}",
            f"Latest test: rc={res.get('exit_code') if res else 'NONE'}  artifacts={len(self.service.list_artifacts())}",
        ]))
        self._set_text(self.fin_diff, self.service.get_diff())

    def _refresh_cce(self) -> None:
        cps = self.service.list_checkpoints()
        self._set_text(self.cce_checkpoints, "\n".join(f"{c['cp_id']} | {'VERIFIED' if c['verified'] else 'CORRUPT'} | {c['state'].get('label')} | {c['sha256'][:12]}" for c in cps) or "(No checkpoints yet.)")
        decs = self.service.list_decisions()
        self._set_text(self.cce_decisions, "\n".join(f"• {d['topic']} ({d['created_at']})\n  {d['rationale']}\n" for d in decs) or "(No decisions yet.)")

    def _refresh_explorer(self) -> None:
        self.file_listbox.delete(0, "end")
        files = self.service.list_project_files()
        for f in files:
            self.file_listbox.insert("end", f)
        self.artifacts_tree.delete(*self.artifacts_tree.get_children())
        for a in self.service.list_artifacts():
            self.artifacts_tree.insert("", "end", values=(a["artifact_id"], a["name"], a["version"], a["bytes"], a["sha256"], a["created_at"]))
        if not files:
            self._set_text(self.explorer_view, "(No files in active workspace.)")

    def _refresh_resources_view(self) -> None:
        data = self.service._cached_inventory
        if not data:
            return
        inv = data["inventory"]
        mem = inv.get("memory", {})
        gpu = data["gpu"]
        avail_ram = mem.get("avail_ram_mib", 0)
        total_ram = mem.get("total_ram_mib", 16087.9)
        free_disk = inv.get("disk_free_gb", 0)
        used_gb = max(0.0, (total_ram - avail_ram) / 1024.0)
        self.res_mini_var.set(f"RAM {used_gb:.1f}/{total_ram/1024:.0f} GB · Disk {free_disk:.1f} GB")
        self.vc_mini_hw.configure(text=f"RAM {avail_ram:.0f} MiB · Disk {free_disk:.1f} GB")
        self.res_sampled_lbl.configure(text=f"Sampled: {data['sampled_at']} (source: {inv.get('source', 'p009')})")
        fits = data["fits_4gb_model"]
        fits_str = f"{'YES' if fits.get('fits') else 'NO'} (usable VRAM: {fits.get('usable_vram_mib', 0):.0f} MiB)" if isinstance(fits, dict) else str(fits)
        if avail_ram < data["owner_ram_reserve_mib"] or free_disk < data["owner_disk_reserve_gb"]:
            self.res_warning_lbl.configure(text=f"⚠ Free RAM ({avail_ram:.0f} MiB) or Disk ({free_disk:.2f} GB) below owner reserve — max sandboxes = {data['max_sandboxes']} (CPU_ONLY safe fallback)", fg=T.WARNING)
        else:
            self.res_warning_lbl.configure(text=f"✓ Healthy headroom — max safe sandboxes: {data['max_sandboxes']}", fg=T.SUCCESS)
        self._set_text(self.res_text, "\n".join([
            f"CPU Cores       : {inv.get('cpu_logical_cores')} (SHA-256 bench: {inv.get('cpu_sha256_bench_ms')} ms)",
            f"RAM Avail/Total : {avail_ram} / {total_ram} MiB ({mem.get('memory_load_pct')}% load)",
            f"Disk Free/Total : {free_disk} / {inv.get('disk_total_gb')} GB",
            f"Owner Reserves  : RAM {data['owner_ram_reserve_mib']} MiB | Disk {data['owner_disk_reserve_gb']} GB",
            f"Max Sandboxes   : {data['max_sandboxes']}",
            "",
            f"GPU             : {gpu.get('name', 'none')} (mode: {gpu.get('mode')})",
            f"VRAM Free/Total : {gpu.get('vram_free_mib', 0)} / {inv.get('gpu', {}).get('vram_total_mib', 0)} MiB",
            f"Fits 4GB model? : {fits_str}",
        ]))

    def _refresh_approvals(self) -> None:
        self.approvals_tree.delete(*self.approvals_tree.get_children())
        for ap in self.service.list_approvals():
            self.approvals_tree.insert("", "end", iid=ap["approval_id"], values=(ap["approval_id"], ap["action"], ap["status"], ap["summary"], ap["created_at"]))
        self.audit_tree.delete(*self.audit_tree.get_children())
        for ev in self.service.list_audit_events():
            self.audit_tree.insert("", "end", values=(ev["seq"], ev["actor"], ev["action"], ev["detail"], ev["event_hash"][:22] + "…"))

    def _refresh_team(self) -> None:
        snap = self.service.team_snapshot()
        self.cluster_tree.delete(*self.cluster_tree.get_children())
        for n in snap["cluster_nodes"]:
            self.cluster_tree.insert("", "end", values=(n["node_id"], n["cpu_cores"], n["avail_ram_mib"], n["usable_ram_mib"], n["vram_free_mib"], n["locality_tag"], n["online"]))
        lines = [f"Banner: {snap['banner']}", f"Route Hint (sim): {snap['route_hint']}", f"Sim Teams: {len(snap['teams'])}", ""]
        for tid, t in snap["teams"].items():
            lines.append(f"Team {tid} — {t['name']}\n  Members: {t['members']}\n  Devices: {t['devices']}")
        self._set_text(self.team_text, "\n".join(lines))

    def _refresh_governance(self) -> None:
        self.gov_tree.delete(*self.gov_tree.get_children())
        gov = self.service.get_brain_governance_status()
        if not gov.get("available"):
            self.gov_summary_lbl.configure(text=gov.get("error", "Unavailable"))
            return
        self.gov_summary_lbl.configure(text=f"Mode: {gov['mode']} | Finalized: {gov['finalized_local_pass']} | Pending: {gov['review_pending']} | LOCKED: {gov['locked']} | Total: {gov['total_phases']} | Release: {gov['release_allowed']}")
        for bn, entries in sorted(gov["batches"].items()):
            for e in entries:
                self.gov_tree.insert("", "end", values=(bn, e["phase"], e["state"], "YES" if e.get("hard_release_gate") else "no", e.get("title", "")))

    def _refresh_settings(self) -> None:
        self.ram_res_var.set(str(self.service.settings.owner_ram_reserve_mib))
        self.disk_res_var.set(str(self.service.settings.owner_disk_reserve_gb))
        self.font_scale_var.set(str(self.service.settings.font_scale))
        self.offline_var.set(self.service.offline_mode)
        self.prov_tree.delete(*self.prov_tree.get_children())
        profs = self.service.list_provider_profiles()
        for pr in profs:
            self.prov_tree.insert("", "end", iid=pr["profile_id"], values=(
                pr["profile_id"], pr["name"], pr["provider_type"], pr["model_id"],
                "STORED" if pr["has_key"] else ("NONE" if pr["is_local"] else "MISSING"),
                "YES" if pr["enabled"] else "NO", f"${pr['spending_cap_usd']:.2f}",
            ))
        self._route_label_to_id: dict[str, str] = {"Local Deterministic (FIXTURE)": FIXTURE_ID}
        id_to_label = {FIXTURE_ID: "Local Deterministic (FIXTURE)"}
        for pr in profs:
            lbl = f"{pr['name']} ({pr['model_id']})"
            self._route_label_to_id[lbl] = pr["profile_id"]
            id_to_label[pr["profile_id"]] = lbl
        opts = list(self._route_label_to_id.keys())
        for role in ROLES:
            pcb, fcb = self._role_combos[role]
            pcb["values"] = opts
            fcb["values"] = ["(None)", *opts]
            a = self.service.router.assignments[role]
            self._role_primary_vars[role].set(id_to_label.get(a.primary_id, "Local Deterministic (FIXTURE)"))
            fb = a.fallback_ids[0] if a.fallback_ids else ""
            self._role_fallback_vars[role].set(id_to_label.get(fb, "(None)") if fb else "(None)")
        self.route_tree.delete(*self.route_tree.get_children())
        for row in self.service.get_role_routing_summary():
            self.route_tree.insert("", "end", values=(
                row["role"], row["primary_label"], row["calls"], row["live_calls"],
                row["fixture_calls"], row["errors"], row["tokens"], f"${row['est_cost_usd']:.5f}",
                row["last_mode"], f"{row['last_latency_ms']:.1f}",
            ))
        lines = ["Adapter States:"] + [f"  • {a['name']:<28} [{a['state']}] — {a['detail']}" for a in self.service.get_adapter_statuses()]
        lines += ["\nVault References (zero secrets exposed):"] + [f"  • {v['ref']}  →  {v['status']}" for v in self.service.get_vault_refs()]
        self._set_text(self.adapters_text, "\n".join(lines))

    # ------------------------------------------------------------------ actions
    def _on_new_task_cta(self) -> None:
        if not self.service.get_active_project():
            self._on_create_demo()
        self.show_panel("chat")
        self.prompt_entry.focus_set()

    def _on_model_selected(self, _e: Any = None) -> None:
        mid = self._model_map.get(self.model_var.get())
        if mid:
            m = self.service.set_model(mid)
            self._set_status(f"Model: {m['label']} [{m['status']}]", T.SUCCESS if m["status"] in {"LIVE", "LIVE_LOCAL"} else T.WARNING)
            self._refresh_header()

    def _on_create_demo(self) -> None:
        try:
            proj = self.service.create_disposable_demo_project()
            self._push_toast("success", "Disposable demo ready", f"Created {proj['branch']} (isolated Git fixture).")
            self._set_status(f"Created disposable demo project on {proj['branch']}", T.SUCCESS)
            self.refresh_all()
        except Exception as exc:
            self._push_toast("danger", "Demo creation failed", str(exc)[:100])
            self._set_status(f"Error creating demo: {exc}", T.DANGER)

    def _on_open_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Open Local Project Directory", parent=self.root)
        if not chosen:
            return
        try:
            proj = self.service.register_project(name=Path(chosen).name, root_path=chosen, branch="worker/local-open", is_disposable=False)
            self._set_status(f"Opened folder: {proj['name']}", T.SUCCESS)
            self.refresh_all()
        except Exception as exc:
            self._set_status(f"Error opening folder: {exc}", T.DANGER)

    def _on_send_prompt(self) -> None:
        text = self.prompt_entry.get("1.0", "end").strip()
        try:
            res = self.service.send_prompt(text)
            self.prompt_entry.delete("1.0", "end")
            self._set_status(f"Prompt handled ({res['status']})", T.SUCCESS if res["status"] in {"FIXTURE", "LIVE"} else T.WARNING)
            self.refresh_all()
        except Exception as exc:
            self._set_status(f"Prompt error: {exc}", T.DANGER)

    def _on_create_plan(self) -> None:
        prompt_text = self.prompt_entry.get("1.0", "end").strip() or None
        try:
            plan = self.service.create_plan(prompt_text)
            self._push_toast("success", "Plan created", f"{plan['plan_id']} ready ({len(plan['tasks'])} tasks).")
            self._set_status(f"Plan {plan['plan_id']} created — awaiting approval", T.WARNING)
            self.show_panel("planner")
            self._refresh_sidebar_badges()
        except Exception as exc:
            self._set_status(f"Plan error: {exc}", T.DANGER)

    def _on_approve_plan(self) -> None:
        try:
            plan = self.service.approve_plan()
            self._push_toast("success", "Plan approved", f"Queued in SQLite WAL ({plan['plan_id']}).")
            self._set_status(f"Plan {plan['plan_id']} APPROVED & queued", T.SUCCESS)
            self.show_panel("orchestrator")
            self._refresh_sidebar_badges()
        except Exception as exc:
            self._set_status(f"Approve error: {exc}", T.DANGER)

    def _on_reject_plan(self) -> None:
        try:
            plan = self.service.reject_plan()
            self._set_status(f"Plan {plan['plan_id']} REJECTED", T.WARNING)
            self._refresh_planner()
            self._refresh_sidebar_badges()
        except Exception as exc:
            self._set_status(f"Reject error: {exc}", T.DANGER)

    def _on_run_next_task(self, simulate_failure: str | None = None) -> None:
        try:
            res = self.service.run_next_task(simulate_failure=simulate_failure)
            self._set_status(f"Task result: {res['status']} {res.get('task_id', '')}", T.SUCCESS if res["status"] == "DONE" else T.DANGER)
            self.refresh_all()
        except Exception as exc:
            self._set_status(f"Run error: {exc}", T.DANGER)

    def _on_run_all_tasks(self) -> None:
        try:
            results = self.service.run_all_tasks()
            done = sum(1 for r in results if r["status"] == "DONE")
            last = results[-1]["status"] if results else "NONE"
            self._push_toast("success" if last in {"DONE", "ALL_DONE"} else "warning", "Orchestrator finished", f"{done} task(s) DONE (last={last}).")
            self._set_status(f"Run complete: {done} task(s) DONE (last={last})", T.SUCCESS if last in {"DONE", "ALL_DONE"} else T.WARNING)
            self.refresh_all()
        except Exception as exc:
            self._set_status(f"Run-all error: {exc}", T.DANGER)

    def _on_toggle_pause(self) -> None:
        self.service.pause_orchestrator(not self.service.paused)
        self._set_status("Orchestrator PAUSED" if self.service.paused else "Orchestrator RESUMED", T.WARNING if self.service.paused else T.SUCCESS)
        self._refresh_orchestrator()

    def _on_cancel_orch(self) -> None:
        self.service.cancel_orchestrator()
        self._set_status("Orchestrator run CANCELLED", T.DANGER)
        self._refresh_orchestrator()

    def _on_retry_selected(self) -> None:
        sel = self.orch_tree.selection()
        if not sel:
            self._set_status("Select a failed/cancelled task to retry.", T.WARNING)
            return
        try:
            res = self.service.retry_task(sel[0])
            self._set_status(f"Retried {res['task_id']} → {res['worker']}", T.SUCCESS)
            self._refresh_orchestrator()
        except Exception as exc:
            self._set_status(f"Retry error: {exc}", T.DANGER)

    def _on_run_custom_cmd(self) -> None:
        raw = self.cmd_entry.get().strip()
        try:
            argv = shlex.split(raw)
            if argv and argv[0] in {"python", "python3"}:
                argv[0] = sys.executable
            res = self.service.run_custom_command(argv)
            self._set_status(f"Command rc={res['exit_code']}", T.SUCCESS if res["exit_code"] == 0 else T.WARNING)
            self._refresh_workers()
        except Exception as exc:
            self._set_status(f"Command blocked/error: {exc}", T.DANGER)

    def _on_run_finalizer(self) -> None:
        try:
            rep = self.service.run_finalizer()
            gate = rep["pipeline_gate"]["status"]
            self._push_toast("success" if gate == "PASS" else "warning", f"Finalizer: {gate}", f"Artifact {rep['artifact']['artifact_id']} saved.")
            self._set_status(f"Finalizer gate: {gate} | Artifact: {rep['artifact']['artifact_id']}", T.SUCCESS if gate == "PASS" else T.WARNING)
            self.refresh_all()
        except Exception as exc:
            self._set_status(f"Finalizer error: {exc}", T.DANGER)

    def _on_commit_worker(self) -> None:
        try:
            res = self.service.commit_worker_branch()
            self._set_status(f"Committed on {res['branch']}: {res['commit'][:10]}", T.SUCCESS)
            self._refresh_finalizer()
        except Exception as exc:
            self._set_status(f"Commit refused: {exc}", T.DANGER)

    def _on_cce_search(self) -> None:
        res = self.service.search_cce(self.cce_query.get())
        lines = [f"Packed tokens: {res['packed_tokens']} | Compacted: {res['compacted_summary_count']}", ""]
        if res["symbols"]:
            lines.append("Symbols: " + ", ".join(res["symbols"]))
        lines.extend(res["matches"] or ["(No matching context entries.)"])
        self._set_text(self.cce_results, "\n".join(lines))

    def _on_verify_backup(self) -> None:
        res = self.service.verify_backup_restore()
        self._set_status(f"Backup/restore verified ({res['digest'][:12]})", T.SUCCESS)

    def _on_file_selected(self, _e: Any = None) -> None:
        sel = self.file_listbox.curselection()
        if not sel:
            return
        rel = self.file_listbox.get(sel[0])
        try:
            self._set_text(self.explorer_view, f"=== {rel} ===\n\n{self.service.read_project_file(rel)}")
        except Exception as exc:
            self._set_text(self.explorer_view, f"BLOCKED: {exc}")

    def _refresh_resources_async(self) -> None:
        def worker() -> None:
            try:
                self.service.get_live_resources(refresh=True)
            except Exception:
                return
            if not self._destroyed:
                self.root.after(0, self._refresh_resources_view)
        threading.Thread(target=worker, daemon=True).start()

    def _on_resolve_approval(self, allow: bool) -> None:
        sel = self.approvals_tree.selection()
        if not sel:
            return
        res = self.service.resolve_approval(sel[0], allow=allow, note="Decided in desktop UI")
        self._set_status(f"Approval {res['approval_id']} → {res['status']}", T.SUCCESS if allow else T.WARNING)
        self._refresh_approvals()
        self._refresh_sidebar_badges()

    def _on_verify_audit(self) -> None:
        ok = self.service.verify_audit_chain()
        self.audit_verify_lbl.configure(text=f"Audit Hash Chain: {'VERIFIED INTACT' if ok else 'TAMPER DETECTED'} ({len(self.service.audit.events)} events)", fg=T.SUCCESS if ok else T.DANGER)
        self._set_status("Audit hash chain verified intact" if ok else "Audit chain FAILED!", T.SUCCESS if ok else T.DANGER)

    def _on_emergency_stop(self) -> None:
        self.service.emergency_stop()
        self._push_toast("danger", "Emergency stop active", "All prompt, worker & command execution halted.")
        self._set_status("EMERGENCY STOP ACTIVE — Click Reset to resume.", T.DANGER)
        self.refresh_all()

    def _on_reset_emergency_stop(self) -> None:
        self.service.reset_emergency_stop()
        self._set_status("Emergency halt cleared.", T.SUCCESS)
        self.refresh_all()

    def _on_vm_probe(self) -> None:
        self.service.probe_vm_runtime(refresh=True)
        self._refresh_vms()
        self._set_status("Baymax VM probe completed (read-only)")

    def _on_vm_create(self, require_kernel_vm: bool) -> None:
        try:
            inst = self.service.vm_create(name="Kernel VM" if require_kernel_vm else "Local Sandbox", require_kernel_vm=require_kernel_vm)
            self._refresh_vms()
            self.vm_tree.selection_set(inst["vm_id"])
            self._refresh_vm_console()
            self._set_status(f"Created {inst['vm_id']} ({inst['mode']})", T.WARNING)
        except Exception as exc:
            self._push_toast("warning", "Kernel VM unavailable", str(exc)[:100])
            self._set_status(f"Blocked: {exc}", T.DANGER)

    def _on_vm_action(self, action: str) -> None:
        sel = self.vm_tree.selection()
        if not sel:
            return
        try:
            res = self.service.vm_action(sel[0], action)
            self._refresh_vms()
            if action != "destroy" and sel[0] in self.vm_tree.get_children():
                self.vm_tree.selection_set(sel[0]); self._refresh_vm_console()
            self._set_status(f"{sel[0]} → {action} ({res.get('state')})", T.SUCCESS)
        except Exception as exc:
            self._set_status(f"VM action error: {exc}", T.DANGER)

    def _on_vm_exec(self) -> None:
        sel = self.vm_tree.selection()
        if not sel:
            return
        try:
            argv = shlex.split(self.vm_cmd_entry.get().strip())
            if argv and argv[0] in {"python", "python3"}:
                argv[0] = sys.executable
            res = self.service.vm_exec(sel[0], argv, by_agent=True)
            self._refresh_vm_console()
            self._set_status(f"Workspace exec rc={res['exit_code']}", T.SUCCESS if res["exit_code"] == 0 else T.WARNING)
        except Exception as exc:
            self._set_status(f"Exec blocked/error: {exc}", T.DANGER)

    def _on_vm_snapshot(self) -> None:
        sel = self.vm_tree.selection()
        if sel:
            m = self.service.vm_snapshot(sel[0], label="ui_manual")
            self._refresh_vm_console()
            self._set_status(f"Snapshot {m['snap_id']} saved", T.SUCCESS)

    def _on_vm_restore(self) -> None:
        sel = self.vm_tree.selection()
        if not sel:
            return
        inst = self.service.vm_manager.instances.get(sel[0])
        if inst and inst.snapshots:
            self.service.vm_restore(sel[0], inst.snapshots[-1]["snap_id"])
            self._refresh_vm_console()

    def _on_vm_toggle_net(self) -> None:
        sel = self.vm_tree.selection()
        if not sel:
            return
        inst = self.service.vm_manager.instances.get(sel[0])
        if inst:
            nm = "ALLOWLIST" if inst.network_mode == "OFFLINE" else "OFFLINE"
            self.service.vm_set_network(sel[0], nm, allowlist=["pypi.org"] if nm == "ALLOWLIST" else [])
            self._refresh_vms(); self.vm_tree.selection_set(sel[0])

    def _on_pv_type_changed(self, _e: Any = None) -> None:
        pt = self.pv_type.get()
        tpl = PROVIDER_TEMPLATES.get(pt, {})
        if self._editing_profile_id is None:
            self.pv_name.set(tpl.get("display_name", pt))
        self.pv_endpoint.set(tpl.get("default_endpoint", "https://"))
        self.pv_auth.set(tpl.get("auth_mode", "bearer"))
        models = tpl.get("models", [])
        self.pv_model_cb["values"] = models
        if models:
            self.pv_model.set(models[0])

    def _on_prov_selected(self, _e: Any = None) -> None:
        sel = self.prov_tree.selection()
        if not sel:
            return
        prof = self.service.router.profiles.get(sel[0])
        if not prof:
            return
        self._editing_profile_id = prof.profile_id
        self.pv_type.set(prof.provider_type); self.pv_name.set(prof.name); self.pv_endpoint.set(prof.endpoint)
        self.pv_model.set(prof.model_id); self.pv_auth.set(prof.auth_mode); self.pv_key.set("")
        self.pv_timeout.set(str(prof.timeout_s)); self.pv_rpm.set(str(prof.rate_limit_rpm))
        self.pv_cap.set(f"{prof.spending_cap_usd:.2f}"); self.pv_enabled.set(prof.enabled); self.pv_private.set(prof.allow_private_context)

    def _on_new_provider(self) -> None:
        self._editing_profile_id = None; self.pv_key.set(""); self._on_pv_type_changed()

    def _on_save_provider(self) -> None:
        try:
            saved = self.service.save_provider_profile(
                profile_id=self._editing_profile_id, name=self.pv_name.get(), provider_type=self.pv_type.get(),
                endpoint=self.pv_endpoint.get(), model_id=self.pv_model.get(), auth_mode=self.pv_auth.get(),
                api_key_plaintext=self.pv_key.get() or None, enabled=self.pv_enabled.get(),
                timeout_s=int(self.pv_timeout.get()), rate_limit_rpm=int(self.pv_rpm.get()),
                spending_cap_usd=float(self.pv_cap.get()), allow_private_context=self.pv_private.get(),
            )
            self._editing_profile_id = saved["profile_id"]; self.pv_key.set("")
            self._refresh_settings(); self._refresh_header()
            self._push_toast("success", "Provider saved", f"{saved['name']} → {saved['vault_backend']}.")
            self._set_status(f"Saved {saved['name']} (key_stored={saved['has_key']})", T.SUCCESS)
        except Exception as exc:
            self._set_status(f"Save error: {exc}", T.DANGER)

    def _on_delete_provider_key(self) -> None:
        if self._editing_profile_id:
            self.service.delete_provider_key(self._editing_profile_id)
            self._refresh_settings()

    def _on_delete_provider_profile(self) -> None:
        if self._editing_profile_id:
            self.service.delete_provider_profile(self._editing_profile_id)
            self._editing_profile_id = None
            self._refresh_settings(); self._refresh_header()

    def _on_scan_ollama(self) -> None:
        models = self.service.discover_ollama_models()
        if models:
            self.pv_type.set("ollama"); self.pv_endpoint.set("http://127.0.0.1:11434/v1"); self.pv_auth.set("none")
            self.pv_model_cb["values"] = models; self.pv_model.set(models[0])
            self._set_text(self.pv_test_out, f"Ollama online: {', '.join(models)}")
        else:
            self._set_text(self.pv_test_out, "Ollama not reachable on http://127.0.0.1:11434.")

    def _on_test_provider(self) -> None:
        sel = self.prov_tree.selection()
        pid = sel[0] if sel else self._editing_profile_id
        if not pid or pid not in self.service.router.profiles:
            self._set_status("Save and select a provider first.", T.WARNING)
            return
        prof = self.service.router.profiles[pid]
        confirmed = prof.is_local() or (self.root.winfo_viewable() and messagebox.askyesno(
            "Confirm API Test", f"Send 1 minimal request ('Reply with exactly: OK') to {prof.name} ({prof.model_id})?\n\nThis may consume provider credits.", parent=self.root,
        ))
        if not confirmed:
            self._set_status("Test cancelled (no call sent).", T.WARNING)
            return
        res = self.service.test_provider_profile(pid, confirmed_may_bill=True)
        self._set_text(self.pv_test_out, f"STATUS: {'OK (LIVE)' if res.ok else f'FAILED ({res.error_kind})'}\nHTTP: {res.http_status} | Latency: {res.latency_ms} ms\nTokens: in={res.prompt_tokens}, out={res.completion_tokens}\n{res.text if res.ok else res.error_detail}")

    def _on_save_role_routing(self) -> None:
        for role in ROLES:
            p_id = self._route_label_to_id.get(self._role_primary_vars[role].get(), FIXTURE_ID)
            fl = self._role_fallback_vars[role].get()
            f_id = self._route_label_to_id.get(fl, "") if fl != "(None)" else ""
            self.service.set_role_assignment(role, p_id, [f_id] if f_id else [])
        self._refresh_settings(); self._refresh_header()
        self._set_status("Role routing saved.", T.SUCCESS)

    def _on_sim_create_team(self) -> None:
        tid = self.service.team_create("Operyn Local Sim Team")
        self._set_status(f"Created SIM team {tid}", T.WARNING); self._refresh_team()

    def _on_sim_add_member(self) -> None:
        teams = list(self.service.team.teams.keys())
        if not teams:
            self._on_sim_create_team(); teams = list(self.service.team.teams.keys())
        self.service.team_simulate_join_and_approve(teams[0], "sim-peer-user")
        self._refresh_team()

    def _on_sim_toggle_consent(self) -> None:
        teams = list(self.service.team.teams.keys())
        if not teams:
            return
        tid = teams[0]
        if "sim-peer-user" not in self.service.team.teams[tid]["members"]:
            self.service.team_simulate_join_and_approve(tid, "sim-peer-user")
        cur = self.service.team.teams[tid]["devices"].get("sim-dev-1", {}).get("active", False)
        self.service.team_toggle_device_consent(tid, "sim-peer-user", "sim-dev-1", consent=not cur)
        self._refresh_team()

    def _on_sim_revoke(self) -> None:
        teams = list(self.service.team.teams.keys())
        if teams:
            self.service.team_revoke_member(teams[0], "sim-peer-user")
            self._refresh_team()

    def _on_toggle_offline(self) -> None:
        self.service.set_offline_mode(self.offline_var.get()); self._refresh_header()

    def _on_save_settings(self) -> None:
        try:
            self.service.update_settings(
                font_scale=float(self.font_scale_var.get()),
                owner_ram_reserve_mib=int(self.ram_res_var.get()),
                owner_disk_reserve_gb=int(self.disk_res_var.get()),
            )
            self._set_status("Settings saved locally.", T.SUCCESS)
            self._refresh_resources_async()
        except Exception as exc:
            self._set_status(f"Invalid setting: {exc}", T.DANGER)

    def close(self) -> None:
        if self._destroyed:
            return
        self._destroyed = True
        if self._owns_service:
            self.service.close()
        if self._on_close_callback is not None:
            self._on_close_callback()
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def launch_app(data_dir: Path | str | None = None, on_close_callback: Callable[[], None] | None = None) -> int:
    _enable_dpi_awareness()
    root = tk.Tk()
    OperynWorkbenchApp(root, data_dir=data_dir, on_close_callback=on_close_callback)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(launch_app())
