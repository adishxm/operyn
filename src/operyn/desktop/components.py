#!/usr/bin/env python3
"""Reusable native PIL/Canvas UI components for Operyn Elite's purple monospace desktop UI."""
from __future__ import annotations

import tkinter as tk
from typing import Any, Callable

from PIL import Image, ImageDraw, ImageTk

from operyn.desktop import theme as T


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _lerp_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def make_gradient_pill_photo(
    width: int,
    height: int,
    radius: int = 10,
    start_hex: str = T.GRAD_START,
    end_hex: str = T.GRAD_END,
    bg_hex: str = T.BG_SIDEBAR,
) -> ImageTk.PhotoImage:
    """Create a smooth 2x-supersampled horizontal gradient rounded rectangle PhotoImage."""
    scale = 2
    sw, sh, sr = width * scale, height * scale, radius * scale
    c1, c2 = _hex_to_rgb(start_hex), _hex_to_rgb(end_hex)
    grad = Image.new("RGB", (sw, sh))
    draw = ImageDraw.Draw(grad)
    for x in range(sw):
        t = x / max(1, sw - 1)
        draw.line([(x, 0), (x, sh)], fill=_lerp_rgb(c1, c2, t))
    mask = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, sw - 1, sh - 1], radius=sr, fill=255)
    base = Image.new("RGB", (sw, sh), _hex_to_rgb(bg_hex))
    base.paste(grad, (0, 0), mask)
    final = base.resize((width, height), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(final)


def make_orb_photo(size: int = 28, bg_hex: str = T.BG_CARD) -> ImageTk.PhotoImage:
    """Create a soft violet glowing agent orb matching the Operyn Master Planner avatar."""
    scale = 3
    s = size * scale
    img = Image.new("RGBA", (s, s), (*_hex_to_rgb(bg_hex), 255))
    draw = ImageDraw.Draw(img)
    cx = cy = s // 2
    for r in range(s // 2 - 2, 0, -1):
        t = r / (s // 2)
        if t > 0.72:
            col = _lerp_rgb(_hex_to_rgb("#6D28D9"), _hex_to_rgb("#261B42"), (t - 0.72) / 0.28)
        else:
            col = _lerp_rgb(_hex_to_rgb("#E9D5FF"), _hex_to_rgb("#7C3AED"), t / 0.72)
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(*col, 255))
    return ImageTk.PhotoImage(img.resize((size, size), Image.Resampling.LANCZOS))


class GradientButton(tk.Canvas):
    """Crisp rounded lavender-purple gradient CTA button with hover & keyboard focus."""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], Any],
        fonts: T.FontScale,
        *,
        width: int = 192,
        height: int = 34,
        radius: int = 8,
        bg_outer: str = T.BG_SIDEBAR,
        start_hex: str = T.GRAD_START,
        end_hex: str = T.GRAD_END,
        fg: str = T.FG_ON_ACCENT,
    ):
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=bg_outer,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            takefocus=1,
        )
        self._text = text
        self._command = command
        self._fonts = fonts
        self._btn_w = width
        self._btn_h = height
        self._r = radius
        self._bg_outer = bg_outer
        self._fg = fg
        self._photo_normal = make_gradient_pill_photo(width, height, radius, start_hex, end_hex, bg_outer)
        self._photo_hover = make_gradient_pill_photo(width, height, radius, T.ACCENT, T.ACCENT_BRIGHT, bg_outer)
        self._img_id = self.create_image(0, 0, anchor="nw", image=self._photo_normal)
        self._txt_id = self.create_text(width // 2, height // 2, text=text, fill=fg, font=fonts.body_bold)
        self.bind("<Enter>", lambda _e: self.itemconfigure(self._img_id, image=self._photo_hover))
        self.bind("<Leave>", lambda _e: self.itemconfigure(self._img_id, image=self._photo_normal))
        self.bind("<Button-1>", lambda _e: self.invoke())
        self.bind("<Return>", lambda _e: self.invoke())
        self.bind("<space>", lambda _e: self.invoke())

    def invoke(self) -> Any:
        return self._command()

    def set_text(self, text: str) -> None:
        self._text = text
        self.itemconfigure(self._txt_id, text=text)


class AvatarBadge(tk.Canvas):
    """Circular monogram avatar (e.g., 'AS' for Aditya Sharma)."""

    def __init__(self, parent: tk.Misc, initials: str, fonts: T.FontScale, *, size: int = 28, bg_outer: str = T.BG_SIDEBAR, bg_circle: str = "#2A2A34", fg: str = T.FG_PRIMARY):
        super().__init__(parent, width=size, height=size, bg=bg_outer, highlightthickness=0, bd=0)
        self.create_oval(1, 1, size - 2, size - 2, fill=bg_circle, outline=T.BORDER_STRONG, width=1)
        self.create_text(size // 2, size // 2, text=initials[:2], fill=fg, font=fonts.micro_bold)


class StatusPill(tk.Label):
    """Rounded-feel semantic pill with dot/icon + label."""

    def __init__(self, parent: tk.Misc, text: str, fonts: T.FontScale, kind: str = "neutral"):
        palette = {
            "success": (T.SUCCESS_BG, T.SUCCESS, T.SUCCESS_BORDER),
            "warning": (T.WARNING_BG, T.WARNING, T.WARNING_BORDER),
            "danger": (T.DANGER_BG, T.DANGER, T.DANGER_BORDER),
            "accent": (T.INFO_BG, T.ACCENT_BRIGHT, T.INFO_BORDER),
            "neutral": (T.BG_ELEVATED, T.FG_SECONDARY, T.BORDER_STRONG),
        }
        bg, fg, bd = palette.get(kind, palette["neutral"])
        super().__init__(
            parent, text=text, bg=bg, fg=fg, font=fonts.micro_bold,
            padx=8, pady=2, highlightthickness=1, highlightbackground=bd,
        )

    def set_status(self, text: str, kind: str = "neutral") -> None:
        palette = {
            "success": (T.SUCCESS_BG, T.SUCCESS, T.SUCCESS_BORDER),
            "warning": (T.WARNING_BG, T.WARNING, T.WARNING_BORDER),
            "danger": (T.DANGER_BG, T.DANGER, T.DANGER_BORDER),
            "accent": (T.INFO_BG, T.ACCENT_BRIGHT, T.INFO_BORDER),
            "neutral": (T.BG_ELEVATED, T.FG_SECONDARY, T.BORDER_STRONG),
        }
        bg, fg, bd = palette.get(kind, palette["neutral"])
        self.configure(text=text, bg=bg, fg=fg, highlightbackground=bd)


class ExecutionDagCanvas(tk.Canvas):
    """Horizontal parallel Worker DAG matching the Operyn purple monospace mockup.

    Draws: Master Planner ──┬── Worker 01 ──┬── Finalizer
                            └── Worker 02 ──┘
    Automatically reflects actual tasks/statuses/dependencies from OperynService
    (never claims fake progress; draws real parallel worker lanes when present).
    """

    def __init__(self, parent: tk.Misc, fonts: T.FontScale, height: int = 126):
        super().__init__(parent, height=height, bg=T.BG_CARD, highlightthickness=0, bd=0)
        self._fonts = fonts
        self._tasks: list[dict[str, Any]] = []
        self._plan_status: str = "NONE"
        self.bind("<Configure>", lambda _e: self.redraw())

    def set_plan_state(self, plan_status: str, tasks: list[dict[str, Any]]) -> None:
        self._plan_status = plan_status
        self._tasks = list(tasks)
        self.redraw()

    def _bezier(self, x0: float, y0: float, x1: float, y1: float, color: str, width: float = 2.0) -> None:
        mx = (x0 + x1) / 2.0
        pts: list[float] = []
        steps = 20
        for i in range(steps + 1):
            t = i / steps
            inv = 1 - t
            # Smooth cubic S-curve
            x = inv**3 * x0 + 3 * inv**2 * t * mx + 3 * inv * t**2 * mx + t**3 * x1
            y = inv**3 * y0 + 3 * inv**2 * t * y0 + 3 * inv * t**2 * y1 + t**3 * y1
            pts.extend([x, y])
        self.create_line(*pts, fill=color, width=width, smooth=True, capstyle="round")

    def _draw_node(self, cx: float, cy: float, state: str, label: str, sub: str, align: str = "center") -> None:
        r = 11
        if state in {"DONE", "APPROVED"}:
            self.create_oval(cx - r - 3, cy - r - 3, cx + r + 3, cy + r + 3, fill=T.SUCCESS_BG, outline="")
            self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=T.SUCCESS, outline=T.SUCCESS)
            self.create_text(cx, cy, text="✓", fill="#071812", font=self._fonts.small_bold)
            sub_col = T.SUCCESS
        elif state in {"RUNNING", "IN_PROGRESS", "AWAITING_APPROVAL"}:
            self.create_oval(cx - r - 5, cy - r - 5, cx + r + 5, cy + r + 5, fill=T.ACCENT_GLOW, outline="")
            self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=T.BG_CARD, outline=T.ACCENT_BRIGHT, width=2)
            self.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, fill=T.ACCENT, outline="")
            sub_col = T.ACCENT
        elif state in {"FAILED", "DENIED", "CANCELLED"}:
            self.create_oval(cx - r - 3, cy - r - 3, cx + r + 3, cy + r + 3, fill=T.DANGER_BG, outline="")
            self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=T.DANGER, outline=T.DANGER)
            self.create_text(cx, cy, text="!", fill="#1F080A", font=self._fonts.small_bold)
            sub_col = T.DANGER
        else:
            self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=T.BG_ELEVATED, outline=T.BORDER_STRONG, width=2)
            self.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill=T.FG_DIM, outline="")
            sub_col = T.FG_MUTED

        if align == "center":
            self.create_text(cx, cy + 23, text=label, fill=T.FG_PRIMARY, font=self._fonts.small_bold, anchor="center")
            self.create_text(cx, cy + 37, text=sub, fill=sub_col, font=self._fonts.micro, anchor="center")
        else:
            self.create_text(cx + 22, cy - 6, text=label, fill=T.FG_PRIMARY, font=self._fonts.small_bold, anchor="w")
            self.create_text(cx + 22, cy + 9, text=sub, fill=sub_col, font=self._fonts.micro, anchor="w")

    def redraw(self) -> None:
        self.delete("all")
        w = max(460, self.winfo_width() or 640)
        h = max(118, self.winfo_height() or 126)

        px = 76
        py = h * 0.44
        fx = w - 82
        fy = h * 0.44
        wx = w * 0.44
        w1y = h * 0.27
        w2y = h * 0.67

        if not self._tasks:
            # Honest empty / ready DAG preview showing Master Planner -> parallel Workers -> Finalizer
            self._bezier(px + 12, py, wx - 14, w1y, T.BORDER_STRONG)
            self._bezier(px + 12, py, wx - 14, w2y, T.BORDER_STRONG)
            self._bezier(wx + 125, w1y, fx - 14, fy, T.BORDER_STRONG)
            self._bezier(wx + 125, w2y, fx - 14, fy, T.BORDER_STRONG)
            self._draw_node(px, py, "WAIT", "Master Planner", "Idle")
            self._draw_node(wx, w1y, "WAIT", "Worker 01", "Ready (parallel)", align="right")
            self._draw_node(wx, w2y, "WAIT", "Worker 02", "Ready (parallel)", align="right")
            self._draw_node(fx, fy, "WAIT", "Finalizer", "Waiting")
            return

        # Map real task list onto Master Planner -> parallel Worker lane(s) -> Finalizer
        done_count = sum(1 for t in self._tasks if t["status"] == "DONE")
        all_done = done_count == len(self._tasks)
        planner_state = "DONE" if self._plan_status == "APPROVED" else ("AWAITING_APPROVAL" if self._plan_status == "AWAITING_APPROVAL" else "WAIT")
        t1 = self._tasks[0]
        t2 = self._tasks[1] if len(self._tasks) > 1 else None
        t3 = self._tasks[2] if len(self._tasks) > 2 else None
        fin_state = "DONE" if all_done else (t3["status"] if t3 else "WAIT")

        def line_col(st: str) -> str:
            if st == "DONE":
                return T.ACCENT
            if st in {"RUNNING", "QUEUED"}:
                return T.ACCENT_MID
            if st == "FAILED":
                return T.DANGER
            return T.BORDER_STRONG

        self._bezier(px + 12, py, wx - 14, w1y, line_col(t1["status"]))
        if t2:
            self._bezier(px + 12, py, wx - 14, w2y, line_col(t2["status"]))
            self._bezier(wx + 135, w1y, fx - 14, fy, line_col(t1["status"]))
            self._bezier(wx + 135, w2y, fx - 14, fy, line_col(t2["status"]))
        else:
            self._bezier(wx + 135, w1y, fx - 14, fy, line_col(t1["status"]))

        self._draw_node(px, py, planner_state, "Master Planner", "Approved" if planner_state == "DONE" else ("Awaiting OK" if planner_state == "AWAITING_APPROVAL" else "Draft"))
        self._draw_node(wx, w1y, t1["status"], f"{t1['worker_id']}", f"{t1['status']} · wave {t1['wave']}", align="right")
        if t2:
            self._draw_node(wx, w2y, t2["status"], f"{t2['worker_id']}", f"{t2['status']} · wave {t2['wave']}", align="right")
        self._draw_node(fx, fy, fin_state, "Finalizer", "Complete" if all_done else ("Waiting" if not t3 else t3["status"]))


class CommandPaletteDialog(tk.Toplevel):
    """Keyboard-accessible Ctrl+K command palette matching Operyn's dark monospace theme."""

    def __init__(self, parent: tk.Misc, fonts: T.FontScale, commands: list[tuple[str, str, Callable[[], Any]]]):
        super().__init__(parent)
        self._commands = commands
        self._filtered: list[tuple[str, str, Callable[[], Any]]] = list(commands)
        self.title("Command Palette")
        self.configure(bg=T.BG_SURFACE, highlightthickness=1, highlightbackground=T.BORDER_ACCENT)
        self.overrideredirect(True)
        self.geometry("540x340")
        self.transient(parent)
        self.grab_set()

        # Center over parent window
        try:
            px = parent.winfo_rootx() + (parent.winfo_width() - 540) // 2
            py = parent.winfo_rooty() + 80
            self.geometry(f"540x340+{max(20, px)}+{max(20, py)}")
        except Exception:
            pass

        hdr = tk.Frame(self, bg=T.BG_INPUT, padx=12, pady=10, highlightthickness=1, highlightbackground=T.BORDER)
        hdr.pack(fill="x")
        tk.Label(hdr, text="⌘", bg=T.BG_INPUT, fg=T.ACCENT, font=fonts.h2).pack(side="left", padx=(0, 8))
        self.query_var = tk.StringVar()
        self.entry = tk.Entry(
            hdr, textvariable=self.query_var, bg=T.BG_INPUT, fg=T.FG_PRIMARY,
            insertbackground=T.ACCENT, relief="flat", bd=0, font=fonts.body,
        )
        self.entry.pack(side="left", fill="x", expand=True)
        tk.Label(hdr, text="ESC", bg=T.BG_ELEVATED, fg=T.FG_MUTED, font=fonts.micro, padx=5, pady=2).pack(side="right")

        self.listbox = tk.Listbox(
            self, bg=T.BG_SURFACE, fg=T.FG_PRIMARY, selectbackground=T.BG_SELECTED,
            selectforeground=T.ACCENT_BRIGHT, relief="flat", bd=0, font=fonts.body,
            highlightthickness=0, activestyle="none",
        )
        self.listbox.pack(fill="both", expand=True, padx=6, pady=6)

        self.query_var.trace_add("write", lambda *_: self._refresh())
        self.entry.bind("<Escape>", lambda _e: self.destroy())
        self.entry.bind("<Return>", lambda _e: self._run_selected())
        self.entry.bind("<Down>", lambda _e: self._move(1))
        self.entry.bind("<Up>", lambda _e: self._move(-1))
        self.listbox.bind("<Double-Button-1>", lambda _e: self._run_selected())
        self.listbox.bind("<Return>", lambda _e: self._run_selected())
        self.bind("<Escape>", lambda _e: self.destroy())

        self._refresh()
        self.entry.focus_set()

    def _refresh(self) -> None:
        q = self.query_var.get().strip().lower()
        self._filtered = [c for c in self._commands if not q or q in c[0].lower() or q in c[1].lower()]
        self.listbox.delete(0, "end")
        for label, group, _ in self._filtered:
            self.listbox.insert("end", f"  {label:<34}  [{group}]")
        if self._filtered:
            self.listbox.selection_set(0)

    def _move(self, delta: int) -> None:
        if not self._filtered:
            return
        sel = self.listbox.curselection()
        idx = sel[0] if sel else 0
        nxt = max(0, min(len(self._filtered) - 1, idx + delta))
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(nxt)
        self.listbox.see(nxt)

    def _run_selected(self) -> None:
        sel = self.listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if 0 <= idx < len(self._filtered):
            cmd = self._filtered[idx][2]
            self.destroy()
            cmd()
