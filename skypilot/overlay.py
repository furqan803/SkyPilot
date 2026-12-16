"""Transparent click-through full-screen Windows overlay for annotations and click ripples."""

from __future__ import annotations

import ctypes
import tkinter as tk

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
TRANS_KEY = "#010203"


def make_click_through(win: tk.Toplevel) -> None:
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT)
    except Exception:
        pass


class ScreenOverlay:
    """Click-through transparent Windows canvas for circles, arrows, labels, answers, and click ripples."""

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

    def clear(self) -> None:
        self.canvas.delete("all")
        if self._fade_job:
            try:
                self.root.after_cancel(self._fade_job)
            except Exception:
                pass
            self._fade_job = None

    def schedule_clear(self, ms: int = 8000) -> None:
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
        self.canvas.create_oval(x - r, y - r, x + r, y + r, outline=color, width=4)
        self.canvas.create_oval(x - 4, y - 4, x + 4, y + 4, fill=color, outline="")
        self.schedule_clear()

    def draw_arrow(self, x1: int, y1: int, x2: int, y2: int, color: str = "#f59e0b") -> None:
        self.canvas.create_line(x1, y1, x2, y2, fill=color, width=4, arrow=tk.LAST, arrowshape=(14, 16, 6))
        self.schedule_clear()

    def draw_label(self, x: int, y: int, text: str, badge: str = "") -> None:
        full = f" {badge}  {text} " if badge else f" {text} "
        tx = max(20, min(self.win.winfo_screenwidth() - 280, x + 14))
        ty = max(72, min(self.win.winfo_screenheight() - 50, y - 24))
        tid = self.canvas.create_text(tx, ty, text=full, fill="#ffffff", font=("Segoe UI", 11, "bold"), anchor="nw")
        bbox = self.canvas.bbox(tid)
        if bbox:
            pad = 6
            rid = self.canvas.create_rectangle(
                bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad,
                fill="#0f172a", outline="#38bdf8", width=2,
            )
            self.canvas.tag_lower(rid, tid)
        self.schedule_clear()

    def draw_answer(self, text: str) -> None:
        sw = self.win.winfo_screenwidth()
        cx = sw // 2
        ty = 110
        tid = self.canvas.create_text(
            cx, ty, text=text, fill="#f8fafc", font=("Segoe UI", 12, "bold"), width=min(680, sw - 120), anchor="n"
        )
        bbox = self.canvas.bbox(tid)
        if bbox:
            pad = 14
            rid = self.canvas.create_rectangle(
                bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad,
                fill="#0b1120", outline="#38bdf8", width=2,
            )
            self.canvas.tag_lower(rid, tid)
        self.schedule_clear(9500)
