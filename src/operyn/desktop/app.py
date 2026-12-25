#!/usr/bin/env python3
"""Operyn Elite native Windows local-first desktop workbench (tkinter/ttk).

Uses TOKENS from operyn.desktop.design_system and delegates all state, persistence,
planning, orchestration, subprocess execution, finalization, audit, resources, and
governance reads to OperynService (operyn.app_service).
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

# Ensure src/ is importable when invoked directly as a script
_SRC_DIR = str(Path(__file__).resolve().parents[2])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from operyn.app_service import APP_VERSION, OperynService
from operyn.desktop.design_system import TOKENS
from operyn.models.providers import PROVIDER_TEMPLATES, ROLES
from operyn.models.router import FIXTURE_ID

# Extended surface colors harmonized with design_system.TOKENS
BG_PRIMARY = TOKENS["bg_primary"]       # #0F172A
BG_SURFACE = TOKENS["bg_surface"]       # #1E293B
BG_ELEVATED = "#273549"
BG_SIDEBAR = "#0B1120"
BORDER = "#334155"
FG_PRIMARY = TOKENS["fg_primary"]       # #F8FAFC
FG_MUTED = TOKENS["fg_muted"]           # #CBD5E1
ACCENT = TOKENS["accent"]               # #38BDF8
SUCCESS = TOKENS["success"]             # #4ADE80
DANGER = TOKENS["danger"]               # #F87171
WARNING = "#FBBF24"
FONT_UI = TOKENS["font_ui"]
FONT_MONO = TOKENS["font_mono"]

NAV_ITEMS: list[tuple[str, str, str]] = [
    ("chat", "Chat & Tasks", "Ctrl+1"),
    ("planner", "Planner", "Ctrl+2"),
    ("orchestrator", "Orchestrator", "Ctrl+3"),
    ("workers", "Workers", "Ctrl+4"),
    ("vms", "Virtual Computers", ""),
    ("finalizer", "Finalizer", "Ctrl+5"),
    ("cce", "Context / CCE", "Ctrl+6"),
    ("explorer", "Explorer & Diff", "Ctrl+7"),
    ("resources", "Resources", "Ctrl+8"),
    ("approvals", "Approvals & Audit", "Ctrl+9"),
    ("team", "Team / Mesh (Sim)", ""),
    ("governance", "Governance", ""),
    ("settings", "Settings & Providers", ""),
]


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
    """Interactive native desktop workbench for Operyn Elite."""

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
        self._busy: bool = False
        self._destroyed: bool = False

        self.nav_buttons: dict[str, tk.Button] = {}
        self.panels: dict[str, tk.Frame] = {}

        # Status StringVars
        self.status_var = tk.StringVar(value="Ready — offline local mode (FIXTURE model)")
        self.project_var = tk.StringVar(value="")
        self.model_var = tk.StringVar(value="")
        self.badge_var = tk.StringVar(value="FIXTURE · OFFLINE")
        self.meter_var = tk.StringVar(value="Tokens: 0 · Est: $0.000000")
        self.branch_var = tk.StringVar(value="Branch: (none)")
        self.sidebar_gov_var = tk.StringVar(value="Governance loading…")
        self.offline_var = tk.BooleanVar(value=self.service.offline_mode)

        self._configure_window()
        self._configure_styles()
        self._build_layout()
        self._bind_shortcuts()

        self.show_panel("chat")
        self.refresh_all()

        if not self._defer_live_probe:
            self.root.after(250, self._refresh_resources_async)

    # ------------------------------------------------------------------ window & theme
    def _configure_window(self) -> None:
        self.root.title("Operyn Elite — Local-First Desktop Workbench")
        self.root.geometry("1280x780")
        self.root.minsize(1024, 680)
        self.root.configure(bg=BG_PRIMARY)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(".", background=BG_PRIMARY, foreground=FG_PRIMARY, font=(FONT_UI, 9))
        style.configure("TFrame", background=BG_PRIMARY)
        style.configure("Surface.TFrame", background=BG_SURFACE)
        style.configure("TLabel", background=BG_PRIMARY, foreground=FG_PRIMARY)
        style.configure("Surface.TLabel", background=BG_SURFACE, foreground=FG_PRIMARY)
        style.configure("Muted.TLabel", background=BG_PRIMARY, foreground=FG_MUTED)
        style.configure("SurfaceMuted.TLabel", background=BG_SURFACE, foreground=FG_MUTED)
        style.configure(
            "TCombobox",
            fieldbackground=BG_ELEVATED,
            background=BG_SURFACE,
            foreground=FG_PRIMARY,
            arrowcolor=FG_PRIMARY,
            bordercolor=BORDER,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", BG_ELEVATED)],
            foreground=[("readonly", FG_PRIMARY)],
            selectbackground=[("readonly", BG_ELEVATED)],
            selectforeground=[("readonly", FG_PRIMARY)],
        )
        style.configure(
            "Treeview",
            background=BG_SURFACE,
            foreground=FG_PRIMARY,
            fieldbackground=BG_SURFACE,
            borderwidth=0,
            rowheight=24,
            font=(FONT_UI, 9),
        )
        style.configure(
            "Treeview.Heading",
            background=BG_ELEVATED,
            foreground=ACCENT,
            font=(FONT_UI, 9, "bold"),
            borderwidth=0,
        )
        style.map("Treeview", background=[("selected", "#0369A1")], foreground=[("selected", FG_PRIMARY)])
        style.configure(
            "Operyn.Horizontal.TProgressbar",
            troughcolor=BG_ELEVATED,
            background=ACCENT,
            thickness=12,
        )
        style.configure("TNotebook", background=BG_PRIMARY, borderwidth=0)
        style.configure("TNotebook.Tab", background=BG_SURFACE, foreground=FG_MUTED, padding=[12, 6], font=(FONT_UI, 9, "bold"))
        style.map("TNotebook.Tab", background=[("selected", BG_ELEVATED)], foreground=[("selected", ACCENT)])

    def _btn(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], Any],
        *,
        bg: str = BG_ELEVATED,
        fg: str = FG_PRIMARY,
        active_bg: str = "#334155",
        bold: bool = False,
        padx: int = 10,
        pady: int = 5,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=active_bg,
            activeforeground=fg,
            relief="flat",
            bd=0,
            cursor="hand2",
            padx=padx,
            pady=pady,
            font=(FONT_UI, 9, "bold" if bold else "normal"),
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
        )

    def _card(self, parent: tk.Widget, title: str | None = None, pady: tuple[int, int] = (0, 8)) -> tk.Frame:
        frame = tk.Frame(parent, bg=BG_SURFACE, highlightthickness=1, highlightbackground=BORDER, padx=12, pady=10)
        frame.pack(fill="x", pady=pady)
        if title:
            tk.Label(frame, text=title, bg=BG_SURFACE, fg=ACCENT, font=(FONT_UI, 10, "bold"), anchor="w").pack(fill="x", pady=(0, 6))
        return frame

    def _textbox(self, parent: tk.Widget, height: int = 8, mono: bool = True, readonly: bool = True) -> scrolledtext.ScrolledText:
        txt = scrolledtext.ScrolledText(
            parent,
            height=height,
            bg="#0B1120",
            fg=FG_PRIMARY,
            insertbackground=ACCENT,
            selectbackground="#0369A1",
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            wrap="word",
            font=(FONT_MONO if mono else FONT_UI, 9),
            padx=8,
            pady=6,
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
        for idx, (key, _label, sc) in enumerate([it for it in NAV_ITEMS if it[2].startswith("Ctrl+")], start=1):
            self.root.bind(f"<Control-Key-{idx}>", lambda _e, k=key: self.show_panel(k))
        self.root.bind("<Control-Return>", lambda _e: self._on_send_prompt() if self.active_panel == "chat" else None)

    # ------------------------------------------------------------------ layout shell
    def _build_layout(self) -> None:
        # Top Header Bar
        header = tk.Frame(self.root, bg=BG_SIDEBAR, height=52, padx=12, pady=8, highlightthickness=1, highlightbackground=BORDER)
        header.pack(side="top", fill="x")

        brand_frame = tk.Frame(header, bg=BG_SIDEBAR)
        brand_frame.pack(side="left")
        tk.Label(brand_frame, text="OPERYN ELITE", bg=BG_SIDEBAR, fg=ACCENT, font=(FONT_UI, 12, "bold")).pack(side="left")
        tk.Label(brand_frame, text=f"  v{APP_VERSION}", bg=BG_SIDEBAR, fg=FG_MUTED, font=(FONT_UI, 8)).pack(side="left", pady=(3, 0))

        self.badge_lbl = tk.Label(
            header,
            textvariable=self.badge_var,
            bg="#422006",
            fg=WARNING,
            font=(FONT_UI, 8, "bold"),
            padx=8,
            pady=3,
        )
        self.badge_lbl.pack(side="left", padx=(12, 0))

        # Project selector controls
        proj_bar = tk.Frame(header, bg=BG_SIDEBAR)
        proj_bar.pack(side="left", padx=(18, 0))
        tk.Label(proj_bar, text="Project:", bg=BG_SIDEBAR, fg=FG_MUTED, font=(FONT_UI, 9)).pack(side="left", padx=(0, 6))
        self.project_combo = ttk.Combobox(proj_bar, textvariable=self.project_var, state="readonly", width=30)
        self.project_combo.pack(side="left")
        self.project_combo.bind("<<ComboboxSelected>>", self._on_project_selected)
        self.btn_new_demo = self._btn(proj_bar, "+ Disposable Demo", self._on_create_demo, bg="#0C4A6E", fg=FG_PRIMARY, padx=8, pady=3)
        self.btn_new_demo.pack(side="left", padx=(6, 0))
        self.btn_open_folder = self._btn(proj_bar, "Open Folder…", self._on_open_folder, padx=8, pady=3)
        self.btn_open_folder.pack(side="left", padx=(6, 0))

        # Right side emergency stop
        right_bar = tk.Frame(header, bg=BG_SIDEBAR)
        right_bar.pack(side="right")
        self.btn_reset_stop = self._btn(right_bar, "Reset Halt", self._on_reset_emergency_stop, bg="#14532D", fg=SUCCESS, padx=8, pady=4)
        self.btn_reset_stop.pack(side="left", padx=(0, 6))
        self.btn_emergency_stop = self._btn(
            right_bar,
            "EMERGENCY STOP",
            self._on_emergency_stop,
            bg="#7F1D1D",
            fg="#FEE2E2",
            active_bg="#991B1B",
            bold=True,
            padx=10,
            pady=4,
        )
        self.btn_emergency_stop.pack(side="left")

        # Main middle area: Sidebar + Content Container
        middle = tk.Frame(self.root, bg=BG_PRIMARY)
        middle.pack(side="top", fill="both", expand=True)

        sidebar = tk.Frame(middle, bg=BG_SIDEBAR, width=238, highlightthickness=1, highlightbackground=BORDER)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        gov_footer = tk.Frame(sidebar, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        gov_footer.pack(side="bottom", fill="x", padx=8, pady=8)
        tk.Label(gov_footer, text="LOCAL GOVERNANCE", bg=BG_SURFACE, fg=WARNING, font=(FONT_UI, 7, "bold"), anchor="w").pack(fill="x")
        tk.Label(gov_footer, textvariable=self.sidebar_gov_var, bg=BG_SURFACE, fg=FG_MUTED, font=(FONT_UI, 8), anchor="w", justify="left", wraplength=200).pack(fill="x", pady=(2, 0))

        tk.Label(sidebar, text="WORKBENCH", bg=BG_SIDEBAR, fg="#64748B", font=(FONT_UI, 8, "bold"), anchor="w").pack(fill="x", padx=12, pady=(10, 4))
        for key, label, shortcut in NAV_ITEMS:
            text = f"  {label}" + (f"  ({shortcut})" if shortcut else "")
            btn = tk.Button(
                sidebar,
                text=text,
                anchor="w",
                command=lambda k=key: self.show_panel(k),
                bg=BG_SIDEBAR,
                fg=FG_MUTED,
                activebackground=BG_SURFACE,
                activeforeground=FG_PRIMARY,
                relief="flat",
                bd=0,
                padx=8,
                pady=5,
                cursor="hand2",
                font=(FONT_UI, 9),
                highlightthickness=1,
                highlightbackground=BG_SIDEBAR,
                highlightcolor=ACCENT,
            )
            btn.pack(fill="x", padx=6, pady=1)
            self.nav_buttons[key] = btn

        self.content = tk.Frame(middle, bg=BG_PRIMARY, padx=14, pady=12)
        self.content.pack(side="left", fill="both", expand=True)

        # Build all 13 real views
        self._build_chat_panel()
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

        # Status Bar
        statusbar = tk.Frame(self.root, bg=BG_SIDEBAR, height=26, padx=12, pady=4, highlightthickness=1, highlightbackground=BORDER)
        statusbar.pack(side="bottom", fill="x")
        self.status_lbl = tk.Label(statusbar, textvariable=self.status_var, bg=BG_SIDEBAR, fg=FG_PRIMARY, font=(FONT_UI, 8), anchor="w")
        self.status_lbl.pack(side="left", fill="x", expand=True)
        tk.Label(statusbar, textvariable=self.branch_var, bg=BG_SIDEBAR, fg=ACCENT, font=(FONT_MONO, 8)).pack(side="right", padx=(12, 0))
        tk.Label(statusbar, textvariable=self.meter_var, bg=BG_SIDEBAR, fg=FG_MUTED, font=(FONT_MONO, 8)).pack(side="right", padx=(12, 0))

    def _new_panel(self, key: str, title: str, subtitle: str) -> tk.Frame:
        p = tk.Frame(self.content, bg=BG_PRIMARY)
        hdr = tk.Frame(p, bg=BG_PRIMARY)
        hdr.pack(fill="x", pady=(0, 8))
        tk.Label(hdr, text=title, bg=BG_PRIMARY, fg=FG_PRIMARY, font=(FONT_UI, 15, "bold"), anchor="w").pack(anchor="w")
        tk.Label(hdr, text=subtitle, bg=BG_PRIMARY, fg=FG_MUTED, font=(FONT_UI, 9), anchor="w").pack(anchor="w")
        self.panels[key] = p
        return p

    def show_panel(self, key: str) -> None:
        if key not in self.panels:
            return
        for k, frame in self.panels.items():
            if k == key:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        for k, btn in self.nav_buttons.items():
            if k == key:
                btn.configure(bg=BG_SURFACE, fg=ACCENT, font=(FONT_UI, 9, "bold"), highlightbackground=ACCENT)
            else:
                btn.configure(bg=BG_SIDEBAR, fg=FG_MUTED, font=(FONT_UI, 9), highlightbackground=BG_SIDEBAR)
        self.active_panel = key
        self._refresh_panel(key)

    def _set_status(self, msg: str, color: str = FG_PRIMARY) -> None:
        self.status_var.set(msg)
        self.status_lbl.configure(fg=color)

    # ------------------------------------------------------------------ 1. Chat & Tasks
    def _build_chat_panel(self) -> None:
        p = self._new_panel(
            "chat",
            "Chat & Tasks",
            "Submit prompts offline using the local FIXTURE model, or create a disposable project to run the full end-to-end slice.",
        )

        # Model + quick action strip
        top = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        top.pack(fill="x", pady=(0, 8))
        tk.Label(top, text="Model:", bg=BG_SURFACE, fg=FG_MUTED, font=(FONT_UI, 9)).pack(side="left", padx=(0, 6))
        self.model_combo = ttk.Combobox(top, textvariable=self.model_var, state="readonly", width=44)
        self.model_combo.pack(side="left")
        self.model_combo.bind("<<ComboboxSelected>>", self._on_model_selected)
        self.btn_quick_plan = self._btn(top, "Create Plan →", self._on_create_plan, bg="#0369A1", fg=FG_PRIMARY, bold=True)
        self.btn_quick_plan.pack(side="right")
        self.btn_quick_demo = self._btn(top, "Cancel Stream", lambda: self._set_status(f"Stream: {self.service.cancel_active_stream()}"))
        self.btn_quick_demo.pack(side="right", padx=(0, 6))

        # Transcript
        self.chat_transcript = self._textbox(p, height=16, mono=False, readonly=True)
        self.chat_transcript.pack(fill="both", expand=True, pady=(0, 8))

        # Composer
        comp = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        comp.pack(fill="x")
        tk.Label(comp, text="Prompt (Ctrl+Enter to send):", bg=BG_SURFACE, fg=FG_MUTED, font=(FONT_UI, 8)).pack(anchor="w")
        row = tk.Frame(comp, bg=BG_SURFACE)
        row.pack(fill="x", pady=(4, 0))
        self.prompt_entry = tk.Text(
            row,
            height=3,
            bg="#0B1120",
            fg=FG_PRIMARY,
            insertbackground=ACCENT,
            relief="flat",
            font=(FONT_UI, 10),
            padx=8,
            pady=6,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
        )
        self.prompt_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.btn_send = self._btn(row, "Send Prompt", self._on_send_prompt, bg="#0284C7", fg=FG_PRIMARY, bold=True, padx=14, pady=12)
        self.btn_send.pack(side="right")

    # ------------------------------------------------------------------ 2. Planner
    def _build_planner_panel(self) -> None:
        p = self._new_panel(
            "planner",
            "Master Planner",
            "Deterministic task decomposition, DAG wave ordering, acceptance criteria, and explicit plan approval gate.",
        )

        bar = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.plan_status_lbl = tk.Label(bar, text="Plan: NONE", bg=BG_SURFACE, fg=WARNING, font=(FONT_UI, 10, "bold"))
        self.plan_status_lbl.pack(side="left")
        self.btn_reject_plan = self._btn(bar, "Reject Plan", self._on_reject_plan, bg="#7F1D1D", fg="#FEE2E2")
        self.btn_reject_plan.pack(side="right")
        self.btn_approve_plan = self._btn(bar, "Approve Plan", self._on_approve_plan, bg="#14532D", fg=SUCCESS, bold=True)
        self.btn_approve_plan.pack(side="right", padx=(0, 6))
        self.btn_create_plan = self._btn(bar, "Create Plan from Prompt", self._on_create_plan, bg="#0369A1", fg=FG_PRIMARY, bold=True)
        self.btn_create_plan.pack(side="right", padx=(0, 6))

        cols = ("wave", "task_id", "title", "worker", "owned_files", "deps", "status")
        self.planner_tree = ttk.Treeview(p, columns=cols, show="headings", height=9)
        widths = {"wave": 55, "task_id": 150, "title": 280, "worker": 85, "owned_files": 120, "deps": 130, "status": 95}
        for c in cols:
            self.planner_tree.heading(c, text=c.upper().replace("_", " "))
            self.planner_tree.column(c, width=widths[c], anchor="w")
        self.planner_tree.pack(fill="both", expand=True, pady=(0, 8))

        self.planner_detail = self._textbox(p, height=8, mono=True, readonly=True)
        self.planner_detail.pack(fill="x")

    # ------------------------------------------------------------------ 3. Orchestrator
    def _build_orchestrator_panel(self) -> None:
        p = self._new_panel(
            "orchestrator",
            "Orchestrator & Queue",
            "Durable SQLite WAL job queue, dependency readiness, bounded execution, pause/cancel/retry, and recovery testing.",
        )

        bar = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.orch_state_lbl = tk.Label(bar, text="State: IDLE", bg=BG_SURFACE, fg=ACCENT, font=(FONT_UI, 10, "bold"))
        self.orch_state_lbl.pack(side="left")
        self.btn_run_all = self._btn(bar, "Run All Ready", self._on_run_all_tasks, bg="#0369A1", fg=FG_PRIMARY, bold=True)
        self.btn_run_all.pack(side="right")
        self.btn_run_next = self._btn(bar, "Run Next Task", self._on_run_next_task, bg="#14532D", fg=SUCCESS, bold=True)
        self.btn_run_next.pack(side="right", padx=(0, 6))
        self.btn_pause_orch = self._btn(bar, "Pause / Resume", self._on_toggle_pause)
        self.btn_pause_orch.pack(side="right", padx=(0, 6))
        self.btn_cancel_orch = self._btn(bar, "Cancel Run", self._on_cancel_orch, bg="#7F1D1D", fg="#FEE2E2")
        self.btn_cancel_orch.pack(side="right", padx=(0, 6))

        prog_card = self._card(p, "Wave Progress")
        self.orch_progress = ttk.Progressbar(prog_card, style="Operyn.Horizontal.TProgressbar", maximum=100, value=0)
        self.orch_progress.pack(fill="x")
        self.orch_progress_lbl = tk.Label(prog_card, text="0 / 0 tasks complete", bg=BG_SURFACE, fg=FG_MUTED, font=(FONT_UI, 8), anchor="w")
        self.orch_progress_lbl.pack(fill="x", pady=(4, 0))

        cols = ("task_id", "wave", "worker", "attempt", "status", "last_error")
        self.orch_tree = ttk.Treeview(p, columns=cols, show="headings", height=10)
        for c, w in [("task_id", 160), ("wave", 55), ("worker", 90), ("attempt", 70), ("status", 110), ("last_error", 360)]:
            self.orch_tree.heading(c, text=c.upper().replace("_", " "))
            self.orch_tree.column(c, width=w, anchor="w")
        self.orch_tree.pack(fill="both", expand=True, pady=(0, 8))

        recovery_bar = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        recovery_bar.pack(fill="x")
        tk.Label(recovery_bar, text="Recovery & resilience:", bg=BG_SURFACE, fg=FG_MUTED, font=(FONT_UI, 9)).pack(side="left")
        self.btn_retry_task = self._btn(recovery_bar, "Retry Selected Task", self._on_retry_selected)
        self.btn_retry_task.pack(side="left", padx=(8, 0))
        self.btn_sim_fail = self._btn(recovery_bar, "Inject Failure (test retry)", lambda: self._on_run_next_task(simulate_failure="model_timeout"))
        self.btn_sim_fail.pack(side="left", padx=(6, 0))

    # ------------------------------------------------------------------ 4. Workers
    def _build_workers_panel(self) -> None:
        p = self._new_panel(
            "workers",
            "Workers & Build Output",
            "Scoped workspace ownership, real subprocess stdout/stderr logs with SHA-256 hashes, and policy-checked command runner.",
        )

        cols = ("worker", "task_id", "owned_files", "status", "updated_at")
        self.worker_tree = ttk.Treeview(p, columns=cols, show="headings", height=6)
        for c, w in [("worker", 95), ("task_id", 165), ("owned_files", 190), ("status", 105), ("updated_at", 180)]:
            self.worker_tree.heading(c, text=c.upper().replace("_", " "))
            self.worker_tree.column(c, width=w, anchor="w")
        self.worker_tree.pack(fill="x", pady=(0, 8))

        cmd_card = self._card(p, "Controlled Subprocess Runner (blocks rm/del/format/shutdown/curl/wget)")
        row = tk.Frame(cmd_card, bg=BG_SURFACE)
        row.pack(fill="x")
        self.cmd_entry = tk.Entry(
            row,
            bg="#0B1120",
            fg=FG_PRIMARY,
            insertbackground=ACCENT,
            relief="flat",
            font=(FONT_MONO, 9),
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        self.cmd_entry.insert(0, "python -m unittest discover -v")
        self.cmd_entry.pack(side="left", fill="x", expand=True, padx=(0, 8), ipady=4)
        self.btn_run_cmd = self._btn(row, "Run Command", self._on_run_custom_cmd, bg="#0369A1", fg=FG_PRIMARY)
        self.btn_run_cmd.pack(side="right")

        tk.Label(p, text="Build & Test Logs (persisted in SQLite WAL):", bg=BG_PRIMARY, fg=FG_MUTED, font=(FONT_UI, 9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))
        self.worker_logs = self._textbox(p, height=13, mono=True, readonly=True)
        self.worker_logs.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 5. Finalizer
    def _build_finalizer_panel(self) -> None:
        p = self._new_panel(
            "finalizer",
            "Finalizer & Safe Commit",
            "Disjoint merge conflict checks, real test gate evaluation, evidence report export, and worker/* branch-only commit.",
        )

        bar = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.fin_gate_lbl = tk.Label(bar, text="Gate: NOT RUN", bg=BG_SURFACE, fg=WARNING, font=(FONT_UI, 10, "bold"))
        self.fin_gate_lbl.pack(side="left")
        self.btn_commit_worker = self._btn(bar, "Commit worker/* Branch", self._on_commit_worker, bg="#14532D", fg=SUCCESS, bold=True)
        self.btn_commit_worker.pack(side="right")
        self.btn_run_finalizer = self._btn(bar, "Run Finalizer & Export Report", self._on_run_finalizer, bg="#0369A1", fg=FG_PRIMARY, bold=True)
        self.btn_run_finalizer.pack(side="right", padx=(0, 6))

        self.fin_policy_lbl = tk.Label(
            p,
            text="Protected main policy: direct merge to main/master is BLOCKED without review + owner authorization + rollback plan.",
            bg="#451A03",
            fg=WARNING,
            font=(FONT_UI, 8, "bold"),
            padx=10,
            pady=6,
            anchor="w",
        )
        self.fin_policy_lbl.pack(fill="x", pady=(0, 8))

        self.fin_summary = self._textbox(p, height=9, mono=True, readonly=True)
        self.fin_summary.pack(fill="x", pady=(0, 8))

        tk.Label(p, text="Unified Diff:", bg=BG_PRIMARY, fg=FG_MUTED, font=(FONT_UI, 9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))
        self.fin_diff = self._textbox(p, height=11, mono=True, readonly=True)
        self.fin_diff.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 6. Context / CCE
    def _build_cce_panel(self) -> None:
        p = self._new_panel(
            "cce",
            "Continuous Context Engine (CCE)",
            "Persistent project state, transcript, decisions, SHA-256 verified checkpoints, symbol retrieval, and restart/resume verification.",
        )

        search_row = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        search_row.pack(fill="x", pady=(0, 8))
        tk.Label(search_row, text="Retrieve:", bg=BG_SURFACE, fg=FG_MUTED).pack(side="left", padx=(0, 6))
        self.cce_query = tk.Entry(
            search_row,
            bg="#0B1120",
            fg=FG_PRIMARY,
            insertbackground=ACCENT,
            relief="flat",
            font=(FONT_UI, 9),
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        self.cce_query.pack(side="left", fill="x", expand=True, padx=(0, 8), ipady=4)
        self.btn_cce_search = self._btn(search_row, "Search Context", self._on_cce_search, bg="#0369A1", fg=FG_PRIMARY)
        self.btn_cce_search.pack(side="left", padx=(0, 6))
        self.btn_backup_verify = self._btn(search_row, "Verify Backup/Restore", self._on_verify_backup)
        self.btn_backup_verify.pack(side="left")

        panes = tk.Frame(p, bg=BG_PRIMARY)
        panes.pack(fill="both", expand=True)
        left = tk.Frame(panes, bg=BG_PRIMARY)
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))
        right = tk.Frame(panes, bg=BG_PRIMARY)
        right.pack(side="left", fill="both", expand=True, padx=(6, 0))

        tk.Label(left, text="Checkpoints (SHA-256 Verified):", bg=BG_PRIMARY, fg=FG_MUTED, font=(FONT_UI, 9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))
        self.cce_checkpoints = self._textbox(left, height=11, mono=True, readonly=True)
        self.cce_checkpoints.pack(fill="both", expand=True, pady=(0, 8))
        tk.Label(left, text="Retrieval Results:", bg=BG_PRIMARY, fg=FG_MUTED, font=(FONT_UI, 9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))
        self.cce_results = self._textbox(left, height=9, mono=True, readonly=True)
        self.cce_results.pack(fill="both", expand=True)

        tk.Label(right, text="Decision Ledger:", bg=BG_PRIMARY, fg=FG_MUTED, font=(FONT_UI, 9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))
        self.cce_decisions = self._textbox(right, height=21, mono=False, readonly=True)
        self.cce_decisions.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 7. Explorer & Diff
    def _build_explorer_panel(self) -> None:
        p = self._new_panel(
            "explorer",
            "Explorer, Diff & Artifacts",
            "Secret-safe project explorer (.env/.pem/.key blocked), unified diff viewer, and SHA-256 registered artifacts.",
        )

        top = tk.Frame(p, bg=BG_PRIMARY)
        top.pack(fill="both", expand=True, pady=(0, 8))

        left = tk.Frame(top, bg=BG_SURFACE, width=280, padx=8, pady=8, highlightthickness=1, highlightbackground=BORDER)
        left.pack(side="left", fill="y", padx=(0, 8))
        left.pack_propagate(False)
        tk.Label(left, text="Workspace Files (secret-safe)", bg=BG_SURFACE, fg=ACCENT, font=(FONT_UI, 9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))
        self.file_listbox = tk.Listbox(
            left,
            bg="#0B1120",
            fg=FG_PRIMARY,
            selectbackground="#0369A1",
            relief="flat",
            font=(FONT_MONO, 9),
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        self.file_listbox.pack(fill="both", expand=True)
        self.file_listbox.bind("<<ListboxSelect>>", self._on_file_selected)
        self._btn(left, "Refresh Tree & Diff", self._refresh_explorer).pack(fill="x", pady=(6, 0))

        right = tk.Frame(top, bg=BG_PRIMARY)
        right.pack(side="left", fill="both", expand=True)
        tk.Label(right, text="File Content / Unified Diff:", bg=BG_PRIMARY, fg=FG_MUTED, font=(FONT_UI, 9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))
        self.explorer_view = self._textbox(right, height=14, mono=True, readonly=True)
        self.explorer_view.pack(fill="both", expand=True)

        tk.Label(p, text="Registered Artifacts (SHA-256):", bg=BG_PRIMARY, fg=FG_MUTED, font=(FONT_UI, 9, "bold"), anchor="w").pack(fill="x", pady=(0, 4))
        cols = ("artifact_id", "name", "version", "bytes", "sha256", "created_at")
        self.artifacts_tree = ttk.Treeview(p, columns=cols, show="headings", height=6)
        for c, w in [("artifact_id", 100), ("name", 220), ("version", 65), ("bytes", 75), ("sha256", 240), ("created_at", 145)]:
            self.artifacts_tree.heading(c, text=c.upper())
            self.artifacts_tree.column(c, width=w, anchor="w")
        self.artifacts_tree.pack(fill="x")

    # ------------------------------------------------------------------ 8. Resources
    def _build_resources_panel(self) -> None:
        p = self._new_panel(
            "resources",
            "Live Baymax Resources",
            "Measured CPU, RAM, Disk, and RTX 4050 VRAM telemetry with owner reserve enforcement and CPU_ONLY fallback.",
        )
        bar = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.res_sampled_lbl = tk.Label(bar, text="Not sampled yet", bg=BG_SURFACE, fg=FG_MUTED, font=(FONT_UI, 9))
        self.res_sampled_lbl.pack(side="left")
        self.btn_res_refresh = self._btn(bar, "Refresh Live Probe", self._refresh_resources_async, bg="#0369A1", fg=FG_PRIMARY)
        self.btn_res_refresh.pack(side="right")

        self.res_warning_lbl = tk.Label(p, text="", bg=BG_PRIMARY, fg=WARNING, font=(FONT_UI, 9, "bold"), anchor="w")
        self.res_warning_lbl.pack(fill="x", pady=(0, 6))

        self.res_text = self._textbox(p, height=18, mono=True, readonly=True)
        self.res_text.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 9. Approvals & Audit
    def _build_approvals_panel(self) -> None:
        p = self._new_panel(
            "approvals",
            "Approvals & Audit Trail",
            "Explicit owner approval queue and tamper-evident hash-chained audit log persisted in SQLite WAL.",
        )

        ap_bar = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        ap_bar.pack(fill="x", pady=(0, 6))
        tk.Label(ap_bar, text="Approval Queue", bg=BG_SURFACE, fg=ACCENT, font=(FONT_UI, 10, "bold")).pack(side="left")
        self.btn_deny_ap = self._btn(ap_bar, "Deny Selected", lambda: self._on_resolve_approval(False), bg="#7F1D1D", fg="#FEE2E2")
        self.btn_deny_ap.pack(side="right")
        self.btn_allow_ap = self._btn(ap_bar, "Approve Selected", lambda: self._on_resolve_approval(True), bg="#14532D", fg=SUCCESS)
        self.btn_allow_ap.pack(side="right", padx=(0, 6))

        ap_cols = ("approval_id", "action", "status", "summary", "created_at")
        self.approvals_tree = ttk.Treeview(p, columns=ap_cols, show="headings", height=6)
        for c, w in [("approval_id", 110), ("action", 120), ("status", 95), ("summary", 400), ("created_at", 145)]:
            self.approvals_tree.heading(c, text=c.upper())
            self.approvals_tree.column(c, width=w, anchor="w")
        self.approvals_tree.pack(fill="x", pady=(0, 10))

        au_bar = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        au_bar.pack(fill="x", pady=(0, 6))
        self.audit_verify_lbl = tk.Label(au_bar, text="Audit Hash Chain: click Verify", bg=BG_SURFACE, fg=FG_MUTED, font=(FONT_UI, 9, "bold"))
        self.audit_verify_lbl.pack(side="left")
        self.btn_verify_audit = self._btn(au_bar, "Verify Hash Chain", self._on_verify_audit, bg="#0369A1", fg=FG_PRIMARY)
        self.btn_verify_audit.pack(side="right")

        au_cols = ("seq", "actor", "action", "detail", "event_hash")
        self.audit_tree = ttk.Treeview(p, columns=au_cols, show="headings", height=11)
        for c, w in [("seq", 50), ("actor", 105), ("action", 160), ("detail", 350), ("event_hash", 190)]:
            self.audit_tree.heading(c, text=c.upper())
            self.audit_tree.column(c, width=w, anchor="w")
        self.audit_tree.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 10. Team / Mesh (SIMULATION ONLY)
    def _build_team_panel(self) -> None:
        p = self._new_panel(
            "team",
            "Team & Mesh View",
            "Local simulation of team invites, separate device opt-in consent, revocation, and multi-node scheduling.",
        )
        tk.Label(
            p,
            text="SIMULATION ONLY — NO REMOTE COMPUTE CONNECTED. Do not claim real peer execution until pairing & security review (B6/B7) pass.",
            bg="#422006",
            fg=WARNING,
            font=(FONT_UI, 9, "bold"),
            padx=10,
            pady=7,
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        bar = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.btn_sim_team = self._btn(bar, "Create Sim Team", self._on_sim_create_team, bg="#0369A1", fg=FG_PRIMARY)
        self.btn_sim_team.pack(side="left", padx=(0, 6))
        self.btn_sim_member = self._btn(bar, "Simulate Invite + Join", self._on_sim_add_member)
        self.btn_sim_member.pack(side="left", padx=(0, 6))
        self.btn_sim_consent = self._btn(bar, "Toggle Device Consent", self._on_sim_toggle_consent)
        self.btn_sim_consent.pack(side="left", padx=(0, 6))
        self.btn_sim_revoke = self._btn(bar, "Revoke Sim Member", self._on_sim_revoke, bg="#7F1D1D", fg="#FEE2E2")
        self.btn_sim_revoke.pack(side="left")

        cols = ("node_id", "cpu_cores", "avail_ram_mib", "usable_ram_mib", "vram_free_mib", "locality", "online")
        self.cluster_tree = ttk.Treeview(p, columns=cols, show="headings", height=6)
        for c, w in [("node_id", 150), ("cpu_cores", 80), ("avail_ram_mib", 110), ("usable_ram_mib", 115), ("vram_free_mib", 110), ("locality", 85), ("online", 75)]:
            self.cluster_tree.heading(c, text=c.upper())
            self.cluster_tree.column(c, width=w, anchor="w")
        self.cluster_tree.pack(fill="x", pady=(0, 8))

        self.team_text = self._textbox(p, height=11, mono=True, readonly=True)
        self.team_text.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 11. Governance
    def _build_governance_panel(self) -> None:
        p = self._new_panel(
            "governance",
            ".brain Governance & Review Batches",
            "Live counts read from .brain/GOVERNANCE-MODE.json, .brain/REVIEW-QUEUE.json, and FINALIZED.json receipts.",
        )
        self.gov_banner = tk.Label(
            p,
            text="RELEASE BLOCKED — Provisional solo development mode (ADR-0008). No unreviewed phase may be claimed as final PASS.",
            bg="#7F1D1D",
            fg="#FEE2E2",
            font=(FONT_UI, 9, "bold"),
            padx=10,
            pady=7,
            anchor="w",
        )
        self.gov_banner.pack(fill="x", pady=(0, 8))

        self.gov_summary_lbl = tk.Label(p, text="", bg=BG_PRIMARY, fg=ACCENT, font=(FONT_UI, 9, "bold"), anchor="w", justify="left", wraplength=980)
        self.gov_summary_lbl.pack(fill="x", pady=(0, 8))

        cols = ("batch", "phase", "state", "hard_gate", "title")
        self.gov_tree = ttk.Treeview(p, columns=cols, show="headings", height=16)
        for c, w in [("batch", 220), ("phase", 70), ("state", 190), ("hard_gate", 85), ("title", 340)]:
            self.gov_tree.heading(c, text=c.upper())
            self.gov_tree.column(c, width=w, anchor="w")
        self.gov_tree.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 12. Virtual Computers (honest VM vs Process Sandbox)
    def _build_vms_panel(self) -> None:
        p = self._new_panel(
            "vms",
            "Virtual Computers & Isolated Runtimes",
            "Honest Baymax virtualization probe, resource quotas, egress policy, snapshots, manual takeover, and live console.",
        )
        self.vm_banner = tk.Label(
            p,
            text="Probing Baymax hypervisor capabilities…",
            bg="#422006",
            fg=WARNING,
            font=(FONT_UI, 9, "bold"),
            padx=10,
            pady=7,
            anchor="w",
            justify="left",
            wraplength=980,
        )
        self.vm_banner.pack(fill="x", pady=(0, 8))

        bar = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=8, highlightthickness=1, highlightbackground=BORDER)
        bar.pack(fill="x", pady=(0, 8))
        self.btn_vm_probe = self._btn(bar, "Probe Capabilities", self._on_vm_probe, bg="#0369A1", fg=FG_PRIMARY)
        self.btn_vm_probe.pack(side="left", padx=(0, 6))
        self.btn_vm_create_real = self._btn(bar, "Create Kernel VM", lambda: self._on_vm_create(require_kernel_vm=True), bg="#451A03", fg=WARNING)
        self.btn_vm_create_real.pack(side="left", padx=(0, 6))
        self.btn_vm_create_sbx = self._btn(bar, "Create Process Sandbox (NOT VM)", lambda: self._on_vm_create(require_kernel_vm=False), bg="#0C4A6E", fg=FG_PRIMARY)
        self.btn_vm_create_sbx.pack(side="left", padx=(0, 6))
        self.btn_vm_destroy = self._btn(bar, "Destroy Selected", lambda: self._on_vm_action("destroy"), bg="#7F1D1D", fg="#FEE2E2")
        self.btn_vm_destroy.pack(side="right")

        cols = ("vm_id", "name", "mode", "kernel_vm", "state", "net", "controller", "gpu")
        self.vm_tree = ttk.Treeview(p, columns=cols, show="headings", height=5)
        for c, w in [("vm_id", 100), ("name", 130), ("mode", 205), ("kernel_vm", 75), ("state", 80), ("net", 75), ("controller", 80), ("gpu", 80)]:
            self.vm_tree.heading(c, text=c.upper())
            self.vm_tree.column(c, width=w, anchor="w")
        self.vm_tree.pack(fill="x", pady=(0, 6))
        self.vm_tree.bind("<<TreeviewSelect>>", lambda _e: self._refresh_vm_console())

        ctl = tk.Frame(p, bg=BG_SURFACE, padx=10, pady=6, highlightthickness=1, highlightbackground=BORDER)
        ctl.pack(fill="x", pady=(0, 6))
        for lbl, act in [("Start", "start"), ("Pause", "pause"), ("Resume", "resume"), ("Stop", "stop"), ("Owner Takeover", "takeover"), ("Return to Agent", "return_control")]:
            self._btn(ctl, lbl, lambda a=act: self._on_vm_action(a), padx=8, pady=3).pack(side="left", padx=(0, 5))
        self._btn(ctl, "Snapshot", self._on_vm_snapshot, padx=8, pady=3).pack(side="left", padx=(8, 5))
        self._btn(ctl, "Restore Latest", self._on_vm_restore, padx=8, pady=3).pack(side="left", padx=(0, 5))
        self._btn(ctl, "Toggle Egress", self._on_vm_toggle_net, padx=8, pady=3).pack(side="right")

        cmd_row = tk.Frame(p, bg=BG_PRIMARY)
        cmd_row.pack(fill="x", pady=(0, 6))
        self.vm_cmd_entry = tk.Entry(cmd_row, bg="#0B1120", fg=FG_PRIMARY, insertbackground=ACCENT, relief="flat", font=(FONT_MONO, 9), highlightthickness=1, highlightbackground=BORDER)
        self.vm_cmd_entry.insert(0, "python -c \"print('hello from isolated workspace')\"")
        self.vm_cmd_entry.pack(side="left", fill="x", expand=True, padx=(0, 6), ipady=4)
        self._btn(cmd_row, "Run in Workspace", self._on_vm_exec, bg="#0369A1", fg=FG_PRIMARY).pack(side="right")

        panes = tk.Frame(p, bg=BG_PRIMARY)
        panes.pack(fill="both", expand=True)
        left = tk.Frame(panes, bg=BG_PRIMARY)
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))
        right = tk.Frame(panes, bg=BG_PRIMARY)
        right.pack(side="left", fill="both", expand=True, padx=(6, 0))
        tk.Label(left, text="Host Virtualization & Blockers (Read-Only Probe):", bg=BG_PRIMARY, fg=FG_MUTED, font=(FONT_UI, 8, "bold"), anchor="w").pack(fill="x")
        self.vm_caps_text = self._textbox(left, height=10, mono=True, readonly=True)
        self.vm_caps_text.pack(fill="both", expand=True)
        tk.Label(right, text="Workspace Console / Logs:", bg=BG_PRIMARY, fg=FG_MUTED, font=(FONT_UI, 8, "bold"), anchor="w").pack(fill="x")
        self.vm_console_text = self._textbox(right, height=10, mono=True, readonly=True)
        self.vm_console_text.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 13. Settings, Providers & Routing
    def _build_settings_panel(self) -> None:
        p = self._new_panel(
            "settings",
            "Settings, Model Providers & Role Routing",
            f"Secrets stored ONLY in {self.service.secret_vault.backend_name} (opaque refs in SQLite; zero plaintext keys saved).",
        )

        self.settings_tabs = ttk.Notebook(p)
        self.settings_tabs.pack(fill="both", expand=True)

        # ---- Tab 1: Model Providers & API Keys ----
        t_prov = tk.Frame(self.settings_tabs, bg=BG_PRIMARY, padx=10, pady=10)
        self.settings_tabs.add(t_prov, text="Model Providers & API Keys")

        cols = ("profile_id", "name", "type", "model_id", "has_key", "enabled", "cap_usd")
        self.prov_tree = ttk.Treeview(t_prov, columns=cols, show="headings", height=5)
        for c, w in [("profile_id", 130), ("name", 135), ("type", 80), ("model_id", 190), ("has_key", 70), ("enabled", 65), ("cap_usd", 70)]:
            self.prov_tree.heading(c, text=c.upper())
            self.prov_tree.column(c, width=w, anchor="w")
        self.prov_tree.pack(fill="x", pady=(0, 8))
        self.prov_tree.bind("<<TreeviewSelect>>", self._on_prov_selected)

        form = self._card(t_prov, "Add / Edit Provider Profile (API Key stored in OS Vault, masked here)")
        self._editing_profile_id: str | None = None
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

        g = tk.Frame(form, bg=BG_SURFACE)
        g.pack(fill="x")
        tk.Label(g, text="Provider:", bg=BG_SURFACE, fg=FG_MUTED).grid(row=0, column=0, sticky="w", pady=2)
        pv_cb = ttk.Combobox(g, textvariable=self.pv_type, values=list(PROVIDER_TEMPLATES.keys()), state="readonly", width=18)
        pv_cb.grid(row=0, column=1, sticky="w", padx=(6, 16))
        pv_cb.bind("<<ComboboxSelected>>", self._on_pv_type_changed)

        tk.Label(g, text="Name:", bg=BG_SURFACE, fg=FG_MUTED).grid(row=0, column=2, sticky="w")
        tk.Entry(g, textvariable=self.pv_name, bg="#0B1120", fg=FG_PRIMARY, relief="flat", width=22).grid(row=0, column=3, sticky="w", padx=(6, 16))

        tk.Label(g, text="Auth:", bg=BG_SURFACE, fg=FG_MUTED).grid(row=0, column=4, sticky="w")
        ttk.Combobox(g, textvariable=self.pv_auth, values=["bearer", "x-api-key", "x-goog-api-key", "none"], state="readonly", width=14).grid(row=0, column=5, sticky="w", padx=6)

        tk.Label(g, text="Endpoint:", bg=BG_SURFACE, fg=FG_MUTED).grid(row=1, column=0, sticky="w", pady=4)
        tk.Entry(g, textvariable=self.pv_endpoint, bg="#0B1120", fg=FG_PRIMARY, relief="flat", width=44).grid(row=1, column=1, columnspan=3, sticky="w", padx=(6, 16))

        tk.Label(g, text="Model ID:", bg=BG_SURFACE, fg=FG_MUTED).grid(row=1, column=4, sticky="w")
        self.pv_model_cb = ttk.Combobox(g, textvariable=self.pv_model, values=PROVIDER_TEMPLATES["openai"]["models"], width=24)
        self.pv_model_cb.grid(row=1, column=5, sticky="w", padx=6)

        tk.Label(g, text="API Key (masked):", bg=BG_SURFACE, fg=FG_MUTED).grid(row=2, column=0, sticky="w", pady=4)
        tk.Entry(g, textvariable=self.pv_key, show="•", bg="#0B1120", fg=FG_PRIMARY, relief="flat", width=36).grid(row=2, column=1, columnspan=2, sticky="w", padx=(6, 16))
        tk.Label(g, text="Timeout(s):", bg=BG_SURFACE, fg=FG_MUTED).grid(row=2, column=3, sticky="e")
        tk.Entry(g, textvariable=self.pv_timeout, bg="#0B1120", fg=FG_PRIMARY, relief="flat", width=6).grid(row=2, column=4, sticky="w", padx=6)
        tk.Label(g, text="RPM / Cap($):", bg=BG_SURFACE, fg=FG_MUTED).grid(row=3, column=0, sticky="w", pady=2)
        rc = tk.Frame(g, bg=BG_SURFACE)
        rc.grid(row=3, column=1, sticky="w", padx=6)
        tk.Entry(rc, textvariable=self.pv_rpm, bg="#0B1120", fg=FG_PRIMARY, relief="flat", width=6).pack(side="left")
        tk.Label(rc, text=" / $", bg=BG_SURFACE, fg=FG_MUTED).pack(side="left")
        tk.Entry(rc, textvariable=self.pv_cap, bg="#0B1120", fg=FG_PRIMARY, relief="flat", width=7).pack(side="left")
        tk.Checkbutton(g, text="Enabled", variable=self.pv_enabled, bg=BG_SURFACE, fg=FG_PRIMARY, selectcolor=BG_PRIMARY, activebackground=BG_SURFACE, activeforeground=FG_PRIMARY).grid(row=3, column=2, sticky="w")
        tk.Checkbutton(g, text="Allow Private Context", variable=self.pv_private, bg=BG_SURFACE, fg=WARNING, selectcolor=BG_PRIMARY, activebackground=BG_SURFACE, activeforeground=WARNING).grid(row=3, column=3, columnspan=2, sticky="w")

        btn_row = tk.Frame(form, bg=BG_SURFACE)
        btn_row.pack(fill="x", pady=(8, 0))
        self.btn_pv_save = self._btn(btn_row, "Save Profile + Key", self._on_save_provider, bg="#0369A1", fg=FG_PRIMARY, bold=True)
        self.btn_pv_save.pack(side="left", padx=(0, 6))
        self.btn_pv_new = self._btn(btn_row, "New Blank", self._on_new_provider)
        self.btn_pv_new.pack(side="left", padx=(0, 6))
        self.btn_pv_test = self._btn(btn_row, "Test Connection (may bill credits)", self._on_test_provider, bg="#14532D", fg=SUCCESS, bold=True)
        self.btn_pv_test.pack(side="left", padx=(0, 6))
        self.btn_pv_ollama = self._btn(btn_row, "Scan Local Ollama", self._on_scan_ollama)
        self.btn_pv_ollama.pack(side="left", padx=(0, 6))
        self._btn(btn_row, "Delete Key", self._on_delete_provider_key).pack(side="right")
        self._btn(btn_row, "Delete Profile", self._on_delete_provider_profile, bg="#7F1D1D", fg="#FEE2E2").pack(side="right", padx=(0, 6))

        tk.Label(t_prov, text="Connection Test Result (sanitized — secrets redacted):", bg=BG_PRIMARY, fg=FG_MUTED, font=(FONT_UI, 8, "bold"), anchor="w").pack(fill="x")
        self.pv_test_out = self._textbox(t_prov, height=5, mono=True, readonly=True)
        self.pv_test_out.pack(fill="both", expand=True)

        # ---- Tab 2: Role Routing & Budgets ----
        t_route = tk.Frame(self.settings_tabs, bg=BG_PRIMARY, padx=10, pady=10)
        self.settings_tabs.add(t_route, text="Role Routing & Budgets")
        rcard = self._card(t_route, "Assign Provider/Model Per Role (FIXTURE stays explicit when offline)")
        self._role_primary_vars: dict[str, tk.StringVar] = {}
        self._role_fallback_vars: dict[str, tk.StringVar] = {}
        self._role_combos: dict[str, tuple[ttk.Combobox, ttk.Combobox]] = {}
        rg = tk.Frame(rcard, bg=BG_SURFACE)
        rg.pack(fill="x")
        tk.Label(rg, text="ROLE", bg=BG_SURFACE, fg=ACCENT, font=(FONT_UI, 8, "bold")).grid(row=0, column=0, sticky="w", padx=(0, 12))
        tk.Label(rg, text="PRIMARY PROVIDER", bg=BG_SURFACE, fg=ACCENT, font=(FONT_UI, 8, "bold")).grid(row=0, column=1, sticky="w", padx=(0, 12))
        tk.Label(rg, text="FALLBACK PROVIDER", bg=BG_SURFACE, fg=ACCENT, font=(FONT_UI, 8, "bold")).grid(row=0, column=2, sticky="w")
        for idx, role in enumerate(ROLES, start=1):
            tk.Label(rg, text=role.upper(), bg=BG_SURFACE, fg=FG_PRIMARY, font=(FONT_UI, 9, "bold")).grid(row=idx, column=0, sticky="w", pady=3, padx=(0, 12))
            pv = tk.StringVar()
            fv = tk.StringVar()
            pcb = ttk.Combobox(rg, textvariable=pv, state="readonly", width=36)
            fcb = ttk.Combobox(rg, textvariable=fv, state="readonly", width=36)
            pcb.grid(row=idx, column=1, sticky="w", padx=(0, 12), pady=2)
            fcb.grid(row=idx, column=2, sticky="w", pady=2)
            self._role_primary_vars[role] = pv
            self._role_fallback_vars[role] = fv
            self._role_combos[role] = (pcb, fcb)
        self._btn(rcard, "Save Role Routing", self._on_save_role_routing, bg="#0369A1", fg=FG_PRIMARY, bold=True).pack(anchor="w", pady=(8, 0))

        rcols = ("role", "primary", "calls", "live", "fixture", "errors", "tokens", "cost_usd", "last_mode", "lat_ms")
        self.route_tree = ttk.Treeview(t_route, columns=rcols, show="headings", height=8)
        for c, w in [("role", 85), ("primary", 205), ("calls", 50), ("live", 45), ("fixture", 55), ("errors", 55), ("tokens", 60), ("cost_usd", 75), ("last_mode", 80), ("lat_ms", 65)]:
            self.route_tree.heading(c, text=c.upper())
            self.route_tree.column(c, width=w, anchor="w")
        self.route_tree.pack(fill="both", expand=True)

        # ---- Tab 3: General, Reserves & Help ----
        t_gen = tk.Frame(self.settings_tabs, bg=BG_PRIMARY, padx=10, pady=10)
        self.settings_tabs.add(t_gen, text="General, Reserves & Help")
        card = self._card(t_gen, "Owner Reserves & Accessibility")
        grid = tk.Frame(card, bg=BG_SURFACE)
        grid.pack(fill="x")
        self.ram_res_var = tk.StringVar(value=str(self.service.settings.owner_ram_reserve_mib))
        self.disk_res_var = tk.StringVar(value=str(self.service.settings.owner_disk_reserve_gb))
        self.font_scale_var = tk.StringVar(value=str(self.service.settings.font_scale))
        self.reduced_motion_var = tk.BooleanVar(value=self.service.settings.reduced_motion)

        tk.Label(grid, text="Owner RAM Reserve (MiB):", bg=BG_SURFACE, fg=FG_MUTED).grid(row=0, column=0, sticky="w", pady=3)
        tk.Entry(grid, textvariable=self.ram_res_var, bg="#0B1120", fg=FG_PRIMARY, relief="flat", width=12).grid(row=0, column=1, sticky="w", padx=(8, 24))
        tk.Label(grid, text="Owner Disk Reserve (GB):", bg=BG_SURFACE, fg=FG_MUTED).grid(row=0, column=2, sticky="w", pady=3)
        tk.Entry(grid, textvariable=self.disk_res_var, bg="#0B1120", fg=FG_PRIMARY, relief="flat", width=12).grid(row=0, column=3, sticky="w", padx=(8, 24))
        tk.Label(grid, text="Font Scale (0.75–2.0):", bg=BG_SURFACE, fg=FG_MUTED).grid(row=1, column=0, sticky="w", pady=3)
        tk.Entry(grid, textvariable=self.font_scale_var, bg="#0B1120", fg=FG_PRIMARY, relief="flat", width=12).grid(row=1, column=1, sticky="w", padx=(8, 24))
        tk.Checkbutton(grid, text="Offline Local Mode (blocks non-loopback API calls)", variable=self.offline_var, bg=BG_SURFACE, fg=FG_PRIMARY, selectcolor=BG_PRIMARY, activebackground=BG_SURFACE, activeforeground=FG_PRIMARY, command=self._on_toggle_offline).grid(row=1, column=2, columnspan=2, sticky="w")
        self._btn(card, "Save Settings", self._on_save_settings, bg="#0369A1", fg=FG_PRIMARY).pack(anchor="w", pady=(8, 0))

        card2 = self._card(t_gen, "Adapter, Vault & Security Status (No Secrets Displayed)")
        self.adapters_text = self._textbox(card2, height=9, mono=True, readonly=True)
        self.adapters_text.pack(fill="x")

        card3 = self._card(t_gen, "Keyboard Shortcuts & Honest Limitations")
        help_body = (
            "Shortcuts:\n"
            "  Ctrl+1 .. Ctrl+9     Switch workbench panels\n"
            "  Ctrl+Enter           Send prompt in Chat & Tasks\n"
            "  Ctrl+Shift+Escape    EMERGENCY STOP (halts all prompt/worker/command execution)\n\n"
            "Honest Boundaries:\n"
            f"  • API keys are stored ONLY in {self.service.secret_vault.backend_name} (never SQLite/settings/Git).\n"
            "  • Live calls only fire when enabled, online, and explicitly configured; FIXTURE stays clearly labeled.\n"
            "  • Kernel VM isolation requires a hypervisor (WSL2/Docker/VirtualBox/QEMU) + free RAM/disk headroom.\n"
            "  • Phases P140–P156 remain strictly LOCKED pending genuine human reviews (batches B1–B7)."
        )
        t = self._textbox(card3, height=7, mono=True, readonly=True)
        self._set_text(t, help_body)
        t.pack(fill="x")

    # ------------------------------------------------------------------ refresh helpers
    def refresh_all(self) -> None:
        self._refresh_header()
        self._refresh_sidebar_gov()
        self._refresh_panel(self.active_panel)

    def _refresh_header(self) -> None:
        projects = self.service.list_projects()
        self._project_map = {f"{p['name']} ({p['branch']})": p["project_id"] for p in projects}
        self.project_combo["values"] = list(self._project_map.keys())
        active = self.service.get_active_project()
        if active:
            self.project_var.set(f"{active['name']} ({active['branch']})")
            self.branch_var.set(f"Branch: {active['branch']}")
        else:
            self.project_var.set("(No project — click + Disposable Demo)")
            self.branch_var.set("Branch: (none)")

        models = self.service.get_model_catalog()
        self._model_map = {m["label"]: m["id"] for m in models}
        self.model_combo["values"] = list(self._model_map.keys())
        active_m = self.service.get_active_model()
        self.model_var.set(active_m["label"])

        if self.service.emergency_stopped:
            self.badge_var.set("EMERGENCY HALTED")
            self.badge_lbl.configure(bg="#7F1D1D", fg="#FEE2E2")
        elif active_m["status"] in {"LIVE", "LIVE_LOCAL"}:
            self.badge_var.set(f"{active_m['status']} PROVIDER")
            self.badge_lbl.configure(bg="#14532D", fg=SUCCESS)
        elif active_m["status"] == "FIXTURE":
            mode = "OFFLINE" if self.service.offline_mode else "LOCAL"
            self.badge_var.set(f"FIXTURE · {mode}")
            self.badge_lbl.configure(bg="#422006", fg=WARNING)
        else:
            self.badge_var.set(active_m["status"])
            self.badge_lbl.configure(bg="#334155", fg=FG_MUTED)

        m = self.service.meter
        self.meter_var.set(f"Tokens: {m.prompt_tokens + m.completion_tokens} · Est: ${m.est_cost_usd:.6f}")

    def _refresh_sidebar_gov(self) -> None:
        gov = self.service.get_brain_governance_status()
        if not gov.get("available"):
            self.sidebar_gov_var.set(".brain status unavailable")
            return
        self.sidebar_gov_var.set(
            f"Local PASS: {gov['finalized_local_pass']}/{gov['total_phases']}\n"
            f"Review Pending: {gov['review_pending']}\n"
            f"LOCKED: {gov['locked']} (P140–P156)\n"
            "RELEASE BLOCKED"
        )

    def _refresh_panel(self, key: str) -> None:
        if key == "chat":
            self._refresh_chat()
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
        proj = self.service.get_active_project()
        if not proj:
            self._set_text(
                self.chat_transcript,
                "Welcome to Operyn Elite (Local-First Desktop Workbench).\n\n"
                "No project is open yet.\n"
                "1. Click '+ Disposable Demo' in the header to create an isolated Git fixture workspace\n"
                "   on a worker/* branch with a real failing unit test (calc.py / test_calc.py).\n"
                "2. Type a prompt below (e.g., 'Fix add bug in calc.py and verify unit tests') and click Send.\n"
                "3. Open Planner → Approve Plan → Orchestrator → Run All Ready → Finalizer → Commit.\n\n"
                "All data stays local in SQLite WAL. No external API calls are made.",
            )
            return
        msgs = self.service.get_messages(proj["project_id"])
        if not msgs:
            self._set_text(
                self.chat_transcript,
                f"Active project: {proj['name']}\nPath: {proj['root_path']}\nBranch: {proj['branch']}\n\n"
                "Conversation is empty. Type a prompt below and press Send Prompt (or Ctrl+Enter).",
            )
            return
        lines = []
        for m in msgs:
            role = "YOU" if m["role"] == "user" else f"OPERYN ({m['provenance']})"
            lines.append(f"── [{m['seq']}] {role} ──\n{m['content']}\n")
        self._set_text(self.chat_transcript, "\n".join(lines))
        self.chat_transcript.see("end")

    def _refresh_planner(self) -> None:
        self.planner_tree.delete(*self.planner_tree.get_children())
        plan = self.service.get_latest_plan()
        if not plan:
            self.plan_status_lbl.configure(text="Plan: NONE — create a plan from your prompt", fg=FG_MUTED)
            self._set_text(self.planner_detail, "No plan generated for the active project yet.")
            return
        color = SUCCESS if plan["status"] == "APPROVED" else (DANGER if plan["status"] == "REJECTED" else WARNING)
        self.plan_status_lbl.configure(text=f"Plan {plan['plan_id']} — {plan['status']} ({len(plan['waves'])} DAG waves)", fg=color)
        for t in plan["tasks"]:
            self.planner_tree.insert(
                "",
                "end",
                values=(t["wave"], t["task_id"], t["title"], t["worker_id"], ", ".join(t["owned_files"]), ", ".join(t["deps"]) or "—", t["status"]),
            )
        detail = [
            f"Prompt: {plan['prompt']}",
            f"Provider: {plan['provider']}  |  Spec status: {plan['spec'].get('status')}",
            f"DAG Waves: {plan['waves']}",
            "",
            "Acceptance Criteria:",
        ]
        for t in plan["tasks"]:
            detail.append(f"  [{t['task_id']}] {t['acceptance']}")
        self._set_text(self.planner_detail, "\n".join(detail))

    def _refresh_orchestrator(self) -> None:
        self.orch_tree.delete(*self.orch_tree.get_children())
        state = "EMERGENCY_HALTED" if self.service.emergency_stopped else ("PAUSED" if self.service.paused else ("CANCELLED" if self.service.cancelled else "READY"))
        color = DANGER if state in {"EMERGENCY_HALTED", "CANCELLED"} else (WARNING if state == "PAUSED" else SUCCESS)
        self.orch_state_lbl.configure(text=f"State: {state}", fg=color)
        tasks = self.service.list_tasks()
        done = sum(1 for t in tasks if t["status"] == "DONE")
        total = len(tasks)
        pct = int((done / total) * 100) if total else 0
        self.orch_progress["value"] = pct
        self.orch_progress_lbl.configure(text=f"{done} / {total} tasks complete ({pct}%)")
        for t in tasks:
            self.orch_tree.insert(
                "",
                "end",
                iid=t["task_id"],
                values=(t["task_id"], t["wave"], t["worker_id"], t["attempt"], t["status"], t["last_error"] or ""),
            )

    def _refresh_workers(self) -> None:
        self.worker_tree.delete(*self.worker_tree.get_children())
        for t in self.service.list_tasks():
            self.worker_tree.insert(
                "",
                "end",
                values=(t["worker_id"], t["task_id"], ", ".join(t["owned_files"]), t["status"], t["updated_at"]),
            )
        logs = self.service.list_build_logs(limit=60)
        if not logs:
            self._set_text(self.worker_logs, "(No build/test logs yet. Run tasks in Orchestrator or execute a command above.)")
        else:
            lines = [f"[{l['created_at']}] [{l['stream']}] {l['task_id'] or 'runner'} (sha256={l['sha256'][:10]})\n{l['content']}\n" for l in logs]
            self._set_text(self.worker_logs, "\n".join(lines))
            self.worker_logs.see("end")

    def _refresh_finalizer(self) -> None:
        res = self.service._last_test_result
        plan = self.service.get_latest_plan()
        proj = self.service.get_active_project()
        if not plan or not proj:
            self.fin_gate_lbl.configure(text="Gate: NO ACTIVE PLAN", fg=FG_MUTED)
            self._set_text(self.fin_summary, "Create and run a plan first.")
            self._set_text(self.fin_diff, "(No diff.)")
            return
        tasks_done = all(t["status"] == "DONE" for t in plan["tasks"])
        passed = bool(res and res.get("exit_code") == 0)
        if passed and tasks_done:
            self.fin_gate_lbl.configure(text="Gate: READY TO FINALIZE / PASS", fg=SUCCESS)
        elif res:
            self.fin_gate_lbl.configure(text=f"Gate: BLOCKED (rc={res.get('exit_code')}, done={tasks_done})", fg=DANGER)
        else:
            self.fin_gate_lbl.configure(text="Gate: AWAITING TEST RUN", fg=WARNING)
        lines = [
            f"Project: {proj['name']}  |  Branch: {proj['branch']}",
            f"Plan: {plan['plan_id']} ({plan['status']})  |  All tasks DONE: {tasks_done}",
            f"Protected main policy: {self.service.check_protected_main_policy()}",
            f"Latest test result: exit_code={res.get('exit_code') if res else 'NONE'}  sha256={(res.get('stdout_sha256', '')[:16]) if res else '—'}",
            f"Artifacts registered: {len(self.service.list_artifacts())}",
        ]
        self._set_text(self.fin_summary, "\n".join(lines))
        self._set_text(self.fin_diff, self.service.get_diff())

    def _refresh_cce(self) -> None:
        cps = self.service.list_checkpoints()
        if not cps:
            self._set_text(self.cce_checkpoints, "(No checkpoints saved yet.)")
        else:
            lines = [
                f"{c['cp_id']} | {'VERIFIED' if c['verified'] else 'CORRUPT'} | {c['state'].get('label')} | sha256={c['sha256'][:14]}"
                for c in cps
            ]
            self._set_text(self.cce_checkpoints, "\n".join(lines))
        decs = self.service.list_decisions()
        if not decs:
            self._set_text(self.cce_decisions, "(No decisions logged yet.)")
        else:
            lines = [f"• {d['topic']} ({d['created_at']})\n  {d['rationale']}\n" for d in decs]
            self._set_text(self.cce_decisions, "\n".join(lines))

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
            self.res_sampled_lbl.configure(text="Click 'Refresh Live Probe' to sample Baymax hardware")
            return
        inv = data["inventory"]
        mem = inv.get("memory", {})
        gpu = data["gpu"]
        self.res_sampled_lbl.configure(text=f"Last sampled: {data['sampled_at']} (source: {inv.get('source', 'p009')})")
        avail_ram = mem.get("avail_ram_mib", 0)
        free_disk = inv.get("disk_free_gb", 0)
        if avail_ram < data["owner_ram_reserve_mib"] or free_disk < data["owner_disk_reserve_gb"]:
            self.res_warning_lbl.configure(
                text=f"WARNING: Free RAM ({avail_ram:.0f} MiB) or Disk ({free_disk:.2f} GB) below owner reserve — max sandboxes = {data['max_sandboxes']} (CPU_ONLY safe fallback)",
                fg=WARNING,
            )
        else:
            self.res_warning_lbl.configure(text=f"Healthy headroom — max safe 512MB sandboxes: {data['max_sandboxes']}", fg=SUCCESS)
        fits = data["fits_4gb_model"]
        fits_str = f"{'YES' if fits.get('fits') else 'NO'} (usable VRAM: {fits.get('usable_vram_mib', 0):.0f} MiB, fallback: {fits.get('fallback', 'CPU_ONLY')})" if isinstance(fits, dict) else str(fits)
        lines = [
            f"CPU Logical Cores     : {inv.get('cpu_logical_cores')} (SHA-256 bench: {inv.get('cpu_sha256_bench_ms')} ms)",
            f"RAM Total / Available : {mem.get('total_ram_mib')} MiB / {avail_ram} MiB ({mem.get('memory_load_pct')}% load)",
            f"Disk Total / Free     : {inv.get('disk_total_gb')} GB / {free_disk} GB",
            f"Owner Reserves        : RAM {data['owner_ram_reserve_mib']} MiB | Disk {data['owner_disk_reserve_gb']} GB",
            f"Max Safe Sandboxes    : {data['max_sandboxes']}",
            "",
            f"GPU Compatible        : {gpu.get('compatible')} (mode: {gpu.get('mode')})",
            f"GPU Name              : {gpu.get('name', 'none')}",
            f"GPU VRAM Free / Total : {gpu.get('vram_free_mib', 0)} / {inv.get('gpu', {}).get('vram_total_mib', 0)} MiB",
            f"GPU Compute Cap / Temp: {gpu.get('compute_cap', 'n/a')} / {inv.get('gpu', {}).get('temperature_c', 'n/a')} C",
            f"Fits 4GB local model? : {fits_str}",
            "",
            "Note: Heavy multi-GB container/VM stacks are intentionally avoided on Baymax.",
        ]
        self._set_text(self.res_text, "\n".join(lines))

    def _refresh_approvals(self) -> None:
        self.approvals_tree.delete(*self.approvals_tree.get_children())
        for ap in self.service.list_approvals():
            self.approvals_tree.insert("", "end", iid=ap["approval_id"], values=(ap["approval_id"], ap["action"], ap["status"], ap["summary"], ap["created_at"]))
        self.audit_tree.delete(*self.audit_tree.get_children())
        for ev in self.service.list_audit_events():
            self.audit_tree.insert("", "end", values=(ev["seq"], ev["actor"], ev["action"], ev["detail"], ev["event_hash"][:24] + "…"))

    def _refresh_team(self) -> None:
        snap = self.service.team_snapshot()
        self.cluster_tree.delete(*self.cluster_tree.get_children())
        for n in snap["cluster_nodes"]:
            self.cluster_tree.insert("", "end", values=(n["node_id"], n["cpu_cores"], n["avail_ram_mib"], n["usable_ram_mib"], n["vram_free_mib"], n["locality_tag"], n["online"]))
        lines = [
            f"Banner: {snap['banner']}",
            f"Preferred Route Hint (sim): {snap['route_hint']}",
            f"Simulated Teams: {len(snap['teams'])}",
            "",
        ]
        for tid, t in snap["teams"].items():
            lines.append(f"Team {tid} — {t['name']}")
            lines.append(f"  Members: {t['members']}")
            lines.append(f"  Devices (separate consent): {t['devices']}")
        if snap["audit"]:
            lines.append("\nRecent Simulation Events:")
            for ev in snap["audit"][:10]:
                lines.append(f"  • {ev}")
        self._set_text(self.team_text, "\n".join(lines))

    def _refresh_governance(self) -> None:
        self.gov_tree.delete(*self.gov_tree.get_children())
        gov = self.service.get_brain_governance_status()
        if not gov.get("available"):
            self.gov_summary_lbl.configure(text=gov.get("error", "Unavailable"))
            return
        self.gov_summary_lbl.configure(
            text=(
                f"Mode: {gov['mode']}  |  Local Finalized: {gov['finalized_local_pass']}  |  "
                f"TEST_PASS_REVIEW_PENDING: {gov['review_pending']}  |  LOCKED: {gov['locked']}  |  "
                f"Total: {gov['total_phases']}  |  Release Allowed: {gov['release_allowed']}"
            )
        )
        for batch_name, entries in sorted(gov["batches"].items()):
            for e in entries:
                self.gov_tree.insert(
                    "",
                    "end",
                    values=(batch_name, e["phase"], e["state"], "YES" if e.get("hard_release_gate") else "no", e.get("title", "")),
                )

    def _refresh_vms(self) -> None:
        caps = self.service._cached_vm_caps
        if caps:
            if caps["kernel_vm_supported"] and caps["kernel_vm_capacity_now"] > 0:
                self.vm_banner.configure(
                    text=f"KERNEL VM READY — Backend: {caps['selected_vm_backend']} | Capacity: {caps['kernel_vm_capacity_now']} VM(s)",
                    bg="#14532D", fg=SUCCESS,
                )
            else:
                self.vm_banner.configure(
                    text=(
                        f"KERNEL VM UNAVAILABLE — Capacity: 0 | Backend: {caps['selected_vm_backend']} | "
                        f"Disk Free: {caps['disk_free_gb']} GB (<{caps['owner_disk_reserve_gb']} GB reserve) | "
                        f"RAM Free: {caps['avail_ram_mib']:.0f} MiB. Use labeled Process Sandbox (NOT VM) for local scoped tests."
                    ),
                    bg="#7F1D1D", fg="#FEE2E2",
                )
            lines = [
                f"OS Edition        : {caps['win_edition']}",
                f"HypervisorPresent : {caps['hypervisor_present']}  |  WSL2: {caps['wsl_detail']}",
                f"Backends Found    : {', '.join(caps['available_backends']) or 'NONE'}",
                f"Kernel VM Cap Now : {caps['kernel_vm_capacity_now']}",
                f"GPU Policy        : {caps['gpu_policy']}",
                "",
                "Blockers:",
            ]
            for b in caps["blockers"]:
                lines.append(f"  • {b}")
            lines.append("\nOwner-Approval Options (Operyn makes ZERO host changes):")
            for opt in caps["owner_action_options"]:
                lines.append(f"  • {opt}")
            self._set_text(self.vm_caps_text, "\n".join(lines))
        else:
            self.vm_banner.configure(text="Click 'Probe Capabilities' to measure real Baymax VM/hypervisor headroom.", bg="#422006", fg=WARNING)
            self._set_text(self.vm_caps_text, "Not probed yet in this session.")

        self.vm_tree.delete(*self.vm_tree.get_children())
        for inst in self.service.list_vm_instances():
            self.vm_tree.insert("", "end", iid=inst["vm_id"], values=(
                inst["vm_id"], inst["name"], inst["mode"],
                "YES" if inst["kernel_vm_isolated"] else "NO",
                inst["state"], inst["network_mode"], inst["controller"], inst["gpu_mode"],
            ))
        self._refresh_vm_console()

    def _refresh_vm_console(self) -> None:
        sel = self.vm_tree.selection()
        if not sel:
            self._set_text(self.vm_console_text, "(Select a workspace/VM above to view console logs and snapshots.)")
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

    def _on_vm_probe(self) -> None:
        self.service.probe_vm_runtime(refresh=True)
        self._refresh_vms()
        self._set_status("Baymax VM capability probe completed (read-only)")

    def _on_vm_create(self, require_kernel_vm: bool) -> None:
        try:
            inst = self.service.vm_create(
                name="Kernel VM" if require_kernel_vm else "Local Sandbox",
                require_kernel_vm=require_kernel_vm,
            )
            self._refresh_vms()
            self.vm_tree.selection_set(inst["vm_id"])
            self._refresh_vm_console()
            self._set_status(f"Created {inst['vm_id']} ({inst['mode']}, kernel_vm_isolated={inst['kernel_vm_isolated']})", WARNING)
        except Exception as exc:
            self._refresh_vms()
            self._set_status(f"Blocked: {exc}", DANGER)

    def _on_vm_action(self, action: str) -> None:
        sel = self.vm_tree.selection()
        if not sel:
            self._set_status("Select a workspace/VM first.", WARNING)
            return
        try:
            res = self.service.vm_action(sel[0], action)
            self._refresh_vms()
            if action != "destroy" and sel[0] in self.vm_tree.get_children():
                self.vm_tree.selection_set(sel[0])
                self._refresh_vm_console()
            self._set_status(f"Workspace {sel[0]} → {action} ({res.get('state')})", SUCCESS)
        except Exception as exc:
            self._set_status(f"VM action error: {exc}", DANGER)

    def _on_vm_exec(self) -> None:
        sel = self.vm_tree.selection()
        if not sel:
            self._set_status("Select a RUNNING workspace/VM first.", WARNING)
            return
        raw = self.vm_cmd_entry.get().strip()
        try:
            argv = shlex.split(raw)
            if argv and argv[0] in {"python", "python3"}:
                argv[0] = sys.executable
            res = self.service.vm_exec(sel[0], argv, by_agent=True)
            self._refresh_vm_console()
            self._set_status(f"Workspace exec rc={res['exit_code']}", SUCCESS if res["exit_code"] == 0 else WARNING)
        except Exception as exc:
            self._set_status(f"Workspace exec blocked/error: {exc}", DANGER)

    def _on_vm_snapshot(self) -> None:
        sel = self.vm_tree.selection()
        if not sel:
            self._set_status("Select a workspace/VM first.", WARNING)
            return
        meta = self.service.vm_snapshot(sel[0], label="ui_manual")
        self._refresh_vm_console()
        self._set_status(f"Snapshot {meta['snap_id']} saved (sha256={meta['digest'][:10]})", SUCCESS)

    def _on_vm_restore(self) -> None:
        sel = self.vm_tree.selection()
        if not sel:
            return
        inst = self.service.vm_manager.instances.get(sel[0])
        if not inst or not inst.snapshots:
            self._set_status("No snapshots available to restore.", WARNING)
            return
        snap_id = inst.snapshots[-1]["snap_id"]
        self.service.vm_restore(sel[0], snap_id)
        self._refresh_vm_console()
        self._set_status(f"Restored snapshot {snap_id}", SUCCESS)

    def _on_vm_toggle_net(self) -> None:
        sel = self.vm_tree.selection()
        if not sel:
            return
        inst = self.service.vm_manager.instances.get(sel[0])
        if not inst:
            return
        new_mode = "ALLOWLIST" if inst.network_mode == "OFFLINE" else "OFFLINE"
        self.service.vm_set_network(sel[0], new_mode, allowlist=["pypi.org"] if new_mode == "ALLOWLIST" else [])
        self._refresh_vms()
        self.vm_tree.selection_set(sel[0])
        self._set_status(f"Network policy set to {new_mode}", WARNING)

    # ---- settings / providers / routing handlers ----
    def _refresh_settings(self) -> None:
        self.ram_res_var.set(str(self.service.settings.owner_ram_reserve_mib))
        self.disk_res_var.set(str(self.service.settings.owner_disk_reserve_gb))
        self.font_scale_var.set(str(self.service.settings.font_scale))
        self.offline_var.set(self.service.offline_mode)

        # Providers table
        self.prov_tree.delete(*self.prov_tree.get_children())
        profs = self.service.list_provider_profiles()
        for pr in profs:
            self.prov_tree.insert("", "end", iid=pr["profile_id"], values=(
                pr["profile_id"], pr["name"], pr["provider_type"], pr["model_id"],
                "STORED" if pr["has_key"] else ("NONE" if pr["is_local"] else "MISSING"),
                "YES" if pr["enabled"] else "NO",
                f"${pr['spending_cap_usd']:.2f}",
            ))

        # Role routing dropdowns & usage table
        self._route_label_to_id: dict[str, str] = {"Local Deterministic (FIXTURE)": FIXTURE_ID}
        id_to_label = {FIXTURE_ID: "Local Deterministic (FIXTURE)"}
        for pr in profs:
            lbl = f"{pr['name']} ({pr['model_id']})"
            self._route_label_to_id[lbl] = pr["profile_id"]
            id_to_label[pr["profile_id"]] = lbl
        primary_opts = list(self._route_label_to_id.keys())
        fallback_opts = ["(None)", *primary_opts]
        for role in ROLES:
            pcb, fcb = self._role_combos[role]
            pcb["values"] = primary_opts
            fcb["values"] = fallback_opts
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

        lines = ["Adapter States:"]
        for a in self.service.get_adapter_statuses():
            lines.append(f"  • {a['name']:<28} [{a['state']}] — {a['detail']}")
        lines.append("\nVault References (zero secrets exposed):")
        for v in self.service.get_vault_refs():
            lines.append(f"  • {v['ref']}  →  {v['status']}")
        self._set_text(self.adapters_text, "\n".join(lines))

    def _on_pv_type_changed(self, _e: Any = None) -> None:
        ptype = self.pv_type.get()
        tpl = PROVIDER_TEMPLATES.get(ptype, {})
        if self._editing_profile_id is None:
            self.pv_name.set(f"{tpl.get('display_name', ptype)}")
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
        self.pv_type.set(prof.provider_type)
        self.pv_name.set(prof.name)
        self.pv_endpoint.set(prof.endpoint)
        self.pv_model.set(prof.model_id)
        self.pv_auth.set(prof.auth_mode)
        self.pv_key.set("")  # NEVER populate masked field with stored secret!
        self.pv_timeout.set(str(prof.timeout_s))
        self.pv_rpm.set(str(prof.rate_limit_rpm))
        self.pv_cap.set(f"{prof.spending_cap_usd:.2f}")
        self.pv_enabled.set(prof.enabled)
        self.pv_private.set(prof.allow_private_context)
        self.pv_model_cb["values"] = PROVIDER_TEMPLATES.get(prof.provider_type, {}).get("models", [])

    def _on_new_provider(self) -> None:
        self._editing_profile_id = None
        self.pv_key.set("")
        self._on_pv_type_changed()

    def _on_save_provider(self) -> None:
        try:
            saved = self.service.save_provider_profile(
                profile_id=self._editing_profile_id,
                name=self.pv_name.get(),
                provider_type=self.pv_type.get(),
                endpoint=self.pv_endpoint.get(),
                model_id=self.pv_model.get(),
                auth_mode=self.pv_auth.get(),
                api_key_plaintext=self.pv_key.get() or None,
                enabled=self.pv_enabled.get(),
                timeout_s=int(self.pv_timeout.get()),
                rate_limit_rpm=int(self.pv_rpm.get()),
                spending_cap_usd=float(self.pv_cap.get()),
                allow_private_context=self.pv_private.get(),
            )
            self._editing_profile_id = saved["profile_id"]
            self.pv_key.set("")  # clear plaintext from UI immediately!
            self._refresh_settings()
            self._refresh_header()
            self._set_status(f"Saved {saved['name']} (vault={saved['vault_backend']}, key_stored={saved['has_key']})", SUCCESS)
        except Exception as exc:
            self._set_status(f"Provider save error: {exc}", DANGER)

    def _on_delete_provider_key(self) -> None:
        if not self._editing_profile_id:
            self._set_status("Select a saved provider profile first.", WARNING)
            return
        ok = self.service.delete_provider_key(self._editing_profile_id)
        self._refresh_settings()
        self._set_status("Stored API key deleted from OS vault." if ok else "No key was stored.", WARNING)

    def _on_delete_provider_profile(self) -> None:
        if not self._editing_profile_id:
            self._set_status("Select a saved provider profile first.", WARNING)
            return
        pid = self._editing_profile_id
        self.service.delete_provider_profile(pid)
        self._editing_profile_id = None
        self._refresh_settings()
        self._refresh_header()
        self._set_status(f"Deleted provider profile {pid}", WARNING)

    def _on_scan_ollama(self) -> None:
        models = self.service.discover_ollama_models(self.pv_endpoint.get() if "127.0.0.1" in self.pv_endpoint.get() or "localhost" in self.pv_endpoint.get() else "http://127.0.0.1:11434")
        if models:
            self.pv_type.set("ollama")
            self.pv_endpoint.set("http://127.0.0.1:11434/v1")
            self.pv_auth.set("none")
            self.pv_model_cb["values"] = models
            self.pv_model.set(models[0])
            self._set_text(self.pv_test_out, f"Found {len(models)} local Ollama model(s): {', '.join(models)}")
            self._set_status(f"Ollama reachable: {len(models)} model(s)", SUCCESS)
        else:
            self._set_text(self.pv_test_out, "Ollama not reachable on http://127.0.0.1:11434 (offline / not installed).")
            self._set_status("Ollama loopback not reachable", WARNING)

    def _on_test_provider(self) -> None:
        sel = self.prov_tree.selection()
        pid = sel[0] if sel else self._editing_profile_id
        if not pid or pid not in self.service.router.profiles:
            self._set_status("Save and select a provider profile before testing.", WARNING)
            return
        prof = self.service.router.profiles[pid]
        confirmed = True
        if not prof.is_local():
            if not self.root.winfo_viewable():
                confirmed = False
            else:
                confirmed = messagebox.askyesno(
                    "Confirm Authorized API Test",
                    f"Send one minimal real request ('Reply with exactly: OK', max 16 tokens) to:\n\n"
                    f"Provider: {prof.name} ({prof.provider_type})\n"
                    f"Endpoint: {prof.endpoint}\n"
                    f"Model: {prof.model_id}\n\n"
                    "This call MAY consume provider credits. Continue?",
                    parent=self.root,
                )
        if not confirmed:
            self._set_status("Test Connection cancelled (no request sent).", WARNING)
            return
        try:
            res = self.service.test_provider_profile(pid, confirmed_may_bill=confirmed)
            if res.ok:
                out = (
                    f"STATUS: OK (LIVE — simulated=False)\n"
                    f"HTTP: {res.http_status} | Latency: {res.latency_ms} ms\n"
                    f"Tokens: in={res.prompt_tokens}, out={res.completion_tokens}, est=${res.est_cost_usd:.6f}\n"
                    f"Response: {res.text}"
                )
                self._set_status(f"LIVE connection OK ({res.latency_ms} ms)", SUCCESS)
            else:
                out = (
                    f"STATUS: FAILED ({res.error_kind})\n"
                    f"HTTP: {res.http_status} | Latency: {res.latency_ms} ms\n"
                    f"Detail: {res.error_detail}"
                )
                self._set_status(f"Connection test failed: {res.error_kind}", DANGER)
            self._set_text(self.pv_test_out, out)
        except Exception as exc:
            self._set_text(self.pv_test_out, f"ERROR: {exc}")
            self._set_status(f"Test error: {exc}", DANGER)

    def _on_save_role_routing(self) -> None:
        for role in ROLES:
            p_lbl = self._role_primary_vars[role].get()
            f_lbl = self._role_fallback_vars[role].get()
            p_id = self._route_label_to_id.get(p_lbl, FIXTURE_ID)
            f_id = self._route_label_to_id.get(f_lbl, "") if f_lbl != "(None)" else ""
            self.service.set_role_assignment(role, p_id, [f_id] if f_id else [])
        self._refresh_settings()
        self._refresh_header()
        self._set_status("Role routing saved to SQLite WAL.", SUCCESS)

    # ------------------------------------------------------------------ actions
    def _on_project_selected(self, _event: Any = None) -> None:
        label = self.project_var.get()
        pid = self._project_map.get(label)
        if pid:
            self.service.select_project(pid)
            self._set_status(f"Switched project to {label}")
            self.refresh_all()

    def _on_model_selected(self, _event: Any = None) -> None:
        label = self.model_var.get()
        mid = self._model_map.get(label)
        if mid:
            m = self.service.set_model(mid)
            self._set_status(f"Model set to {m['label']} [{m['status']}]", WARNING if m["status"] != "FIXTURE" else FG_PRIMARY)
            self._refresh_header()

    def _on_create_demo(self) -> None:
        try:
            proj = self.service.create_disposable_demo_project()
            self._set_status(f"Created disposable demo project on {proj['branch']}", SUCCESS)
            self.refresh_all()
        except Exception as exc:
            self._set_status(f"Error creating demo: {exc}", DANGER)
            if self.root.winfo_viewable():
                messagebox.showerror("Create Demo Error", str(exc), parent=self.root)

    def _on_open_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Open Local Project Directory", parent=self.root)
        if not chosen:
            return
        try:
            proj = self.service.register_project(name=Path(chosen).name, root_path=chosen, branch="worker/local-open", is_disposable=False)
            self._set_status(f"Opened folder: {proj['name']}", SUCCESS)
            self.refresh_all()
        except Exception as exc:
            self._set_status(f"Error opening folder: {exc}", DANGER)

    def _on_send_prompt(self) -> None:
        text = self.prompt_entry.get("1.0", "end").strip()
        try:
            res = self.service.send_prompt(text)
            self.prompt_entry.delete("1.0", "end")
            self._set_status(f"Prompt handled ({res['status']})", SUCCESS if res["status"] == "FIXTURE" else WARNING)
            self._refresh_header()
            self._refresh_chat()
        except Exception as exc:
            self._set_status(f"Prompt error: {exc}", DANGER)

    def _on_create_plan(self) -> None:
        prompt_text = self.prompt_entry.get("1.0", "end").strip() or None
        try:
            plan = self.service.create_plan(prompt_text)
            self._set_status(f"Plan {plan['plan_id']} created — awaiting approval", WARNING)
            self.show_panel("planner")
        except Exception as exc:
            self._set_status(f"Plan error: {exc}", DANGER)

    def _on_approve_plan(self) -> None:
        try:
            plan = self.service.approve_plan()
            self._set_status(f"Plan {plan['plan_id']} APPROVED & queued in SQLite WAL", SUCCESS)
            self._refresh_planner()
            self._refresh_approvals()
            self.show_panel("orchestrator")
        except Exception as exc:
            self._set_status(f"Approve error: {exc}", DANGER)

    def _on_reject_plan(self) -> None:
        try:
            plan = self.service.reject_plan()
            self._set_status(f"Plan {plan['plan_id']} REJECTED", WARNING)
            self._refresh_planner()
            self._refresh_approvals()
        except Exception as exc:
            self._set_status(f"Reject error: {exc}", DANGER)

    def _on_run_next_task(self, simulate_failure: str | None = None) -> None:
        try:
            res = self.service.run_next_task(simulate_failure=simulate_failure)
            color = SUCCESS if res["status"] == "DONE" else (DANGER if res["status"] in {"FAILED", "DENIED"} else WARNING)
            self._set_status(f"Task result: {res['status']} {res.get('task_id', '')} {res.get('summary', res.get('error', ''))}".strip(), color)
            self._refresh_orchestrator()
            self._refresh_workers()
            self._refresh_header()
        except Exception as exc:
            self._set_status(f"Run error: {exc}", DANGER)

    def _on_run_all_tasks(self) -> None:
        try:
            results = self.service.run_all_tasks()
            done = sum(1 for r in results if r["status"] == "DONE")
            last = results[-1]["status"] if results else "NONE"
            self._set_status(f"Run complete: {done} task(s) DONE (last={last})", SUCCESS if last in {"DONE", "ALL_DONE"} else WARNING)
            self._refresh_orchestrator()
            self._refresh_workers()
            self._refresh_finalizer()
            self._refresh_header()
        except Exception as exc:
            self._set_status(f"Run-all error: {exc}", DANGER)

    def _on_toggle_pause(self) -> None:
        self.service.pause_orchestrator(not self.service.paused)
        self._set_status("Orchestrator PAUSED" if self.service.paused else "Orchestrator RESUMED", WARNING if self.service.paused else SUCCESS)
        self._refresh_orchestrator()

    def _on_cancel_orch(self) -> None:
        self.service.cancel_orchestrator()
        self._set_status("Orchestrator run CANCELLED", DANGER)
        self._refresh_orchestrator()

    def _on_retry_selected(self) -> None:
        sel = self.orch_tree.selection()
        if not sel:
            self._set_status("Select a failed/cancelled task to retry.", WARNING)
            return
        try:
            res = self.service.retry_task(sel[0])
            self._set_status(f"Retried {res['task_id']} → reassigned to {res['worker']}", SUCCESS)
            self._refresh_orchestrator()
        except Exception as exc:
            self._set_status(f"Retry error: {exc}", DANGER)

    def _on_run_custom_cmd(self) -> None:
        raw = self.cmd_entry.get().strip()
        if not raw:
            self._set_status("Enter a command to execute.", WARNING)
            return
        try:
            argv = shlex.split(raw)
            if argv and argv[0] in {"python", "python3"}:
                argv[0] = sys.executable
            res = self.service.run_custom_command(argv)
            self._set_status(f"Command finished: exit_code={res['exit_code']}", SUCCESS if res["exit_code"] == 0 else WARNING)
            self._refresh_workers()
        except Exception as exc:
            self._set_status(f"Command blocked/error: {exc}", DANGER)

    def _on_run_finalizer(self) -> None:
        try:
            rep = self.service.run_finalizer()
            gate = rep["pipeline_gate"]["status"]
            self._set_status(f"Finalizer gate: {gate} | Artifact: {rep['artifact']['artifact_id']}", SUCCESS if gate == "PASS" else WARNING)
            self._refresh_finalizer()
            self._refresh_explorer()
            self._refresh_cce()
        except Exception as exc:
            self._set_status(f"Finalizer error: {exc}", DANGER)

    def _on_commit_worker(self) -> None:
        try:
            res = self.service.commit_worker_branch()
            self._set_status(f"Committed on {res['branch']}: {res['commit'][:10]}", SUCCESS)
            self._refresh_finalizer()
            self._refresh_cce()
        except Exception as exc:
            self._set_status(f"Commit refused: {exc}", DANGER)

    def _on_cce_search(self) -> None:
        q = self.cce_query.get()
        res = self.service.search_cce(q)
        lines = [f"Packed tokens: {res['packed_tokens']}  |  Compacted older msgs: {res['compacted_summary_count']}", ""]
        if res["symbols"]:
            lines.append("Python AST symbol hits: " + ", ".join(res["symbols"]))
        for m in res["matches"]:
            lines.append(m)
        if not res["matches"] and not res["symbols"]:
            lines.append("(No matching context entries.)")
        self._set_text(self.cce_results, "\n".join(lines))
        self._set_status(f"CCE search returned {len(res['matches'])} hit(s)")

    def _on_verify_backup(self) -> None:
        res = self.service.verify_backup_restore()
        self._set_status(f"Backup/restore verified (sha256={res['digest'][:12]})", SUCCESS)
        self._refresh_approvals()

    def _on_file_selected(self, _event: Any = None) -> None:
        sel = self.file_listbox.curselection()
        if not sel:
            return
        rel = self.file_listbox.get(sel[0])
        try:
            content = self.service.read_project_file(rel)
            self._set_text(self.explorer_view, f"=== {rel} ===\n\n{content}")
        except Exception as exc:
            self._set_text(self.explorer_view, f"BLOCKED: {exc}")

    def _refresh_resources_async(self) -> None:
        def worker() -> None:
            try:
                self.service.get_live_resources(refresh=True)
            except Exception as exc:
                if not self._destroyed:
                    self.root.after(0, lambda: self._set_status(f"Resource probe error: {exc}", WARNING))
                return
            if not self._destroyed:
                self.root.after(0, self._refresh_resources_view)

        threading.Thread(target=worker, daemon=True).start()

    def _on_resolve_approval(self, allow: bool) -> None:
        sel = self.approvals_tree.selection()
        if not sel:
            self._set_status("Select an approval entry first.", WARNING)
            return
        try:
            res = self.service.resolve_approval(sel[0], allow=allow, note="Decided in desktop UI")
            self._set_status(f"Approval {res['approval_id']} → {res['status']}", SUCCESS if allow else WARNING)
            self._refresh_approvals()
        except Exception as exc:
            self._set_status(f"Approval error: {exc}", DANGER)

    def _on_verify_audit(self) -> None:
        ok = self.service.verify_audit_chain()
        self.audit_verify_lbl.configure(
            text=f"Audit Hash Chain: {'VERIFIED INTACT' if ok else 'TAMPER DETECTED'} ({len(self.service.audit.events)} events)",
            fg=SUCCESS if ok else DANGER,
        )
        self._set_status("Audit hash chain verified intact" if ok else "Audit chain verification FAILED!", SUCCESS if ok else DANGER)

    def _on_emergency_stop(self) -> None:
        self.service.emergency_stop()
        self._refresh_header()
        self._refresh_orchestrator()
        self._refresh_approvals()
        self._set_status("EMERGENCY STOP ACTIVE — All execution halted. Click Reset Halt to resume.", DANGER)

    def _on_reset_emergency_stop(self) -> None:
        self.service.reset_emergency_stop()
        self._refresh_header()
        self._refresh_orchestrator()
        self._refresh_approvals()
        self._set_status("Emergency halt cleared — normal offline local mode resumed.", SUCCESS)

    def _on_sim_create_team(self) -> None:
        tid = self.service.team_create("Operyn Local Sim Team")
        self._set_status(f"Created SIMULATED team {tid}", WARNING)
        self._refresh_team()

    def _on_sim_add_member(self) -> None:
        teams = list(self.service.team.teams.keys())
        if not teams:
            self._on_sim_create_team()
            teams = list(self.service.team.teams.keys())
        self.service.team_simulate_join_and_approve(teams[0], "sim-peer-user")
        self._set_status("Added simulated member (SIMULATION ONLY)", WARNING)
        self._refresh_team()

    def _on_sim_toggle_consent(self) -> None:
        teams = list(self.service.team.teams.keys())
        if not teams:
            self._set_status("Create a sim team & add a member first.", WARNING)
            return
        tid = teams[0]
        if "sim-peer-user" not in self.service.team.teams[tid]["members"]:
            self.service.team_simulate_join_and_approve(tid, "sim-peer-user")
        cur = self.service.team.teams[tid]["devices"].get("sim-dev-1", {}).get("active", False)
        self.service.team_toggle_device_consent(tid, "sim-peer-user", "sim-dev-1", consent=not cur)
        self._set_status(f"Simulated device consent set to {not cur}", WARNING)
        self._refresh_team()

    def _on_sim_revoke(self) -> None:
        teams = list(self.service.team.teams.keys())
        if not teams:
            return
        self.service.team_revoke_member(teams[0], "sim-peer-user")
        self._set_status("Revoked simulated member & disabled simulated device", WARNING)
        self._refresh_team()

    def _on_toggle_offline(self) -> None:
        self.service.set_offline_mode(self.offline_var.get())
        self._refresh_header()

    def _on_save_settings(self) -> None:
        try:
            self.service.update_settings(
                font_scale=float(self.font_scale_var.get()),
                owner_ram_reserve_mib=int(self.ram_res_var.get()),
                owner_disk_reserve_gb=int(self.disk_res_var.get()),
            )
            self._set_status("Settings saved locally to settings.json", SUCCESS)
            self._refresh_resources_async()
        except Exception as exc:
            self._set_status(f"Invalid setting: {exc}", DANGER)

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
