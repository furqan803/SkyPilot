"""Transparent click-through full-screen Windows overlay for live animated drawing,
custom-styled on-screen text ("write that in red"), annotations, and click ripples.
"""

from __future__ import annotations

import ctypes
import math
import tkinter as tk
from typing import Any

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
TRANS_KEY = "#010203"

NAMED_COLORS = {
    "red": "#ef4444",
    "green": "#22c55e",
    "blue": "#3b82f6",
    "cyan": "#38bdf8",
    "yellow": "#facc15",
    "amber": "#f59e0b",
    "orange": "#f97316",
    "purple": "#a855f7",
    "pink": "#ec4899",
    "white": "#f8fafc",
    "black": "#0b0f19",
    "gray": "#94a3b8",
    "grey": "#94a3b8",
    "dark": "#0b1120",
}


def resolve_color(name_or_hex: str | None, default: str) -> str:
    if not name_or_hex:
        return default
    raw = name_or_hex.strip().lower()
    if raw in NAMED_COLORS:
        return NAMED_COLORS[raw]
    if raw.startswith("#") and len(raw) in (4, 7):
        return raw
    return default


def make_click_through(win: tk.Toplevel) -> None:
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT)
    except Exception:
        pass


class ScreenOverlay:
    """Click-through transparent Windows canvas supporting:
    - Custom-colored on-screen text & answer cards ("write that in red")
    - Live animated artistic sketches (polylines, rects, ovals, arrows, titles, stars)
    - UI annotations (circle, arrow, step badge, label) and click ripples
    """

    def __init__(self, root: tk.Tk):
        self.root = root
        self.win = tk.Toplevel(root)
        self.win.title("SkyPilot Overlay")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-transparentcolor", TRANS_KEY)
        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
        self.win.geometry(f"{sw}x{sh}+0+0")
        self.win.configure(bg=TRANS_KEY)

        self.canvas = tk.Canvas(self.win, width=sw, height=sh, bg=TRANS_KEY, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        make_click_through(self.win)
        self._fade_job: str | None = None
        self._anim_jobs: list[str] = []

        # User-customizable on-screen text style ("write that in red", "bigger text", etc.)
        self.text_color: str = "#f8fafc"
        self.bg_color: str = "#0b1120"
        self.border_color: str = "#38bdf8"
        self.font_size: int = 13

    def set_style(self, text_color: str = "", bg_color: str = "", border_color: str = "", font_size: int = 0) -> None:
        if text_color:
            self.text_color = resolve_color(text_color, self.text_color)
        if bg_color:
            self.bg_color = resolve_color(bg_color, self.bg_color)
        if border_color:
            self.border_color = resolve_color(border_color, self.border_color)
        if 9 <= font_size <= 36:
            self.font_size = font_size

    def clear(self) -> None:
        for job in self._anim_jobs:
            try:
                self.root.after_cancel(job)
            except Exception:
                pass
        self._anim_jobs.clear()
        self.canvas.delete("all")
        if self._fade_job:
            try:
                self.root.after_cancel(self._fade_job)
            except Exception:
                pass
            self._fade_job = None

    def schedule_clear(self, ms: int = 12000) -> None:
        if self._fade_job:
            try:
                self.root.after_cancel(self._fade_job)
            except Exception:
                pass
        self._fade_job = self.root.after(ms, self.clear)

    def flash_click(self, x: int, y: int, label: str = "") -> None:
        items = [
            self.canvas.create_oval(x - 18, y - 18, x + 18, y + 18, outline="#38bdf8", width=3),
            self.canvas.create_oval(x - 6, y - 6, x + 6, y + 6, fill="#38bdf8", outline=""),
        ]
        if label:
            items.append(
                self.canvas.create_text(
                    x + 22, y - 12, text=label[:32], fill="#38bdf8", font=("Segoe UI", 9, "bold"), anchor="w"
                )
            )

        def cleanup():
            for i in items:
                try:
                    self.canvas.delete(i)
                except Exception:
                    pass

        self.root.after(700, cleanup)

    def draw_circle(self, x: int, y: int, r: int = 36, color: str = "#38bdf8") -> None:
        c = resolve_color(color, "#38bdf8")
        self.canvas.create_oval(x - r, y - r, x + r, y + r, outline=c, width=4)
        self.canvas.create_oval(x - 4, y - 4, x + 4, y + 4, fill=c, outline="")
        self.schedule_clear()

    def draw_arrow(self, x1: int, y1: int, x2: int, y2: int, color: str = "#f59e0b") -> None:
        c = resolve_color(color, "#f59e0b")
        self.canvas.create_line(x1, y1, x2, y2, fill=c, width=4, arrow=tk.LAST, arrowshape=(14, 16, 6))
        self.schedule_clear()

    def draw_label(self, x: int, y: int, text: str, badge: str = "", color: str = "") -> None:
        full = f" {badge}  {text} " if badge else f" {text} "
        fg = resolve_color(color, self.text_color)
        tx = max(20, min(self.win.winfo_screenwidth() - 280, x + 14))
        ty = max(72, min(self.win.winfo_screenheight() - 50, y - 24))
        tid = self.canvas.create_text(tx, ty, text=full, fill=fg, font=("Segoe UI", 11, "bold"), anchor="nw")
        bbox = self.canvas.bbox(tid)
        if bbox:
            pad = 6
            rid = self.canvas.create_rectangle(
                bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad,
                fill=self.bg_color, outline=self.border_color, width=2,
            )
            self.canvas.tag_lower(rid, tid)
        self.schedule_clear()

    def draw_answer(self, text: str, text_color: str = "", bg_color: str = "") -> None:
        fg = resolve_color(text_color, self.text_color)
        bg = resolve_color(bg_color, self.bg_color)
        border = fg if text_color else self.border_color
        sw = self.win.winfo_screenwidth()
        cx = sw // 2
        ty = 112
        tid = self.canvas.create_text(
            cx, ty, text=text, fill=fg, font=("Segoe UI", self.font_size, "bold"),
            width=min(720, sw - 120), anchor="n",
        )
        bbox = self.canvas.bbox(tid)
        if bbox:
            pad = 16
            rid = self.canvas.create_rectangle(
                bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad,
                fill=bg, outline=border, width=2,
            )
            self.canvas.tag_lower(rid, tid)
        self.schedule_clear(11000)

    def draw_scene(self, title: str, elements: list[dict[str, Any]], keep_ms: int = 25000) -> None:
        """Render an animated Skydive-style live illustration right on the transparent screen overlay.

        Coordinates in `elements` use a 0..1000 normalized canvas inside a centered dark-glass artboard
        so the model can sketch diagrams, stick figures, icons, and captions cleanly at any resolution.
        """
        self.clear()
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        bw = min(920, sw - 120)
        bh = min(560, sh - 200)
        bx0 = (sw - bw) // 2
        by0 = max(108, (sh - bh) // 2)

        def sx(nx: float) -> float:
            return bx0 + (max(0.0, min(1000.0, float(nx))) / 1000.0) * bw

        def sy(ny: float) -> float:
            return by0 + 48 + (max(0.0, min(1000.0, float(ny))) / 1000.0) * (bh - 64)

        # Draw sleek artboard card
        self.canvas.create_rectangle(bx0, by0, bx0 + bw, by0 + bh, fill="#0b1120", outline="#38bdf8", width=3)
        if title:
            self.canvas.create_text(
                bx0 + bw // 2, by0 + 24, text=title, fill="#f8fafc", font=("Segoe UI", 16, "bold")
            )

        def render_one(el: dict[str, Any]) -> None:
            kind = str(el.get("type") or "").lower()
            color = resolve_color(str(el.get("color") or ""), "#38bdf8")
            fill = resolve_color(str(el.get("fill") or ""), "") if el.get("fill") else ""
            width = int(el.get("width") or 3)

            if kind in ("circle", "oval"):
                cx, cy = sx(el.get("x", 500)), sy(el.get("y", 500))
                rx = (float(el.get("r", 45)) / 1000.0) * bw
                ry = (float(el.get("ry", el.get("r", 45))) / 1000.0) * (bh - 64)
                self.canvas.create_oval(cx - rx, cy - ry, cx + rx, cy + ry, outline=color, fill=fill, width=width)
            elif kind == "rect":
                x1, y1 = sx(el.get("x1", 200)), sy(el.get("y1", 200))
                x2, y2 = sx(el.get("x2", 400)), sy(el.get("y2", 400))
                self.canvas.create_rectangle(x1, y1, x2, y2, outline=color, fill=fill, width=width)
            elif kind == "line":
                x1, y1 = sx(el.get("x1", 100)), sy(el.get("y1", 100))
                x2, y2 = sx(el.get("x2", 300)), sy(el.get("y2", 300))
                self.canvas.create_line(x1, y1, x2, y2, fill=color, width=width, capstyle=tk.ROUND)
            elif kind == "arrow":
                x1, y1 = sx(el.get("x1", 100)), sy(el.get("y1", 100))
                x2, y2 = sx(el.get("x2", 300)), sy(el.get("y2", 300))
                self.canvas.create_line(x1, y1, x2, y2, fill=color, width=width, arrow=tk.LAST, arrowshape=(12, 14, 5))
            elif kind in ("polyline", "polygon"):
                pts = el.get("points") or []
                flat: list[float] = []
                for p in pts:
                    if isinstance(p, (list, tuple)) and len(p) >= 2:
                        flat.extend([sx(p[0]), sy(p[1])])
                if len(flat) >= 4:
                    if kind == "polygon":
                        self.canvas.create_polygon(*flat, outline=color, fill=fill, width=width)
                    else:
                        self.canvas.create_line(*flat, fill=color, width=width, smooth=bool(el.get("smooth", False)), capstyle=tk.ROUND)
            elif kind == "star":
                cx, cy = sx(el.get("x", 500)), sy(el.get("y", 500))
                r_out = (float(el.get("r", 45)) / 1000.0) * bw
                r_in = r_out * 0.45
                pts = []
                for i in range(10):
                    ang = math.radians(i * 36 - 90)
                    rr = r_out if i % 2 == 0 else r_in
                    pts.extend([cx + math.cos(ang) * rr, cy + math.sin(ang) * rr])
                self.canvas.create_polygon(*pts, outline=color, fill=fill or color, width=2)
            elif kind in ("text", "label", "title"):
                tx, ty = sx(el.get("x", 500)), sy(el.get("y", 500))
                txt = str(el.get("text") or "")
                size = int(el.get("size") or (15 if kind == "title" else 12))
                self.canvas.create_text(tx, ty, text=txt, fill=color, font=("Segoe UI", size, "bold"))

        # Animate elements stroke-by-stroke (every 85ms) just like Skydive!
        for idx, el in enumerate(elements[:80]):
            job = self.root.after(idx * 85, lambda e=el: render_one(e))
            self._anim_jobs.append(job)

        self.schedule_clear(max(keep_ms, len(elements) * 85 + 15000))
