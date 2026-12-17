"""Dedicated dark-glass output popup window for viewing and copying summaries, scripts, and code.

Can be opened inside the running SkyPilot Tkinter app (`open_output_popup(root, ...)`)
or launched standalone by the Antigravity MCP server (`python -m skypilot.popup ...`).
"""

from __future__ import annotations

import argparse
import os
import sys
import tkinter as tk
from tkinter import filedialog


KIND_STYLES = {
    "script":  {"badge": "SCRIPT",  "color": "#a855f7", "font": ("Consolas", 10), "ext": ".txt"},
    "code":    {"badge": "CODE",    "color": "#38bdf8", "font": ("Consolas", 10), "ext": ".py"},
    "summary": {"badge": "SUMMARY", "color": "#22c55e", "font": ("Segoe UI", 10), "ext": ".md"},
    "notes":   {"badge": "NOTES",   "color": "#f59e0b", "font": ("Segoe UI", 10), "ext": ".md"},
}


def open_output_popup(
    parent: tk.Misc | None,
    title: str,
    content: str,
    kind: str = "summary",
) -> tk.Misc:
    """Open a sleek, always-on-top popup window to view, copy, or save a summary or script."""
    style = KIND_STYLES.get((kind or "summary").lower(), KIND_STYLES["summary"])
    standalone = parent is None
    win = tk.Tk() if standalone else tk.Toplevel(parent)
    win.title(f"SkyPilot — {title or style['badge']}")
    win.configure(bg="#0b0f19")
    win.attributes("-topmost", True)

    w, h = 720, 480
    sw = win.winfo_screenwidth()
    sh = win.winfo_screenheight()
    x = max(40, (sw - w) // 2)
    y = max(70, (sh - h) // 2)
    win.geometry(f"{w}x{h}+{x}+{y}")
    win.minsize(480, 300)

    # Outer accent border
    border = tk.Frame(win, bg=style["color"], padx=1, pady=1)
    border.pack(fill="both", expand=True)

    body = tk.Frame(border, bg="#0b0f19", padx=14, pady=12)
    body.pack(fill="both", expand=True)

    # Header row
    hdr = tk.Frame(body, bg="#0b0f19")
    hdr.pack(fill="x", pady=(0, 8))

    tk.Label(
        hdr,
        text=f" {style['badge']} ",
        bg=style["color"],
        fg="#0b0f19",
        font=("Segoe UI", 8, "bold"),
        padx=6,
        pady=2,
    ).pack(side="left", padx=(0, 10))

    tk.Label(
        hdr,
        text=title or f"SkyPilot {style['badge'].title()}",
        fg="#f8fafc",
        bg="#0b0f19",
        font=("Segoe UI", 11, "bold"),
        anchor="w",
    ).pack(side="left", fill="x", expand=True)

    lines_cnt = len(content.splitlines()) or 1
    tk.Label(
        hdr,
        text=f"{lines_cnt} lines  •  {len(content)} chars",
        fg="#94a3b8",
        bg="#0b0f19",
        font=("Segoe UI", 8),
    ).pack(side="right")

    # Scrollable text viewer
    text_wrap = tk.Frame(body, bg="#111827", padx=1, pady=1)
    text_wrap.pack(fill="both", expand=True)

    sb = tk.Scrollbar(text_wrap, bg="#1e293b", troughcolor="#0f172a")
    sb.pack(side="right", fill="y")

    txt = tk.Text(
        text_wrap,
        wrap="word" if kind.lower() in ("summary", "notes") else "none",
        bg="#111827",
        fg="#f1f5f9",
        insertbackground="#38bdf8",
        selectbackground="#2563eb",
        selectforeground="#ffffff",
        relief="flat",
        font=style["font"],
        padx=12,
        pady=10,
        yscrollcommand=sb.set,
    )
    txt.pack(side="left", fill="both", expand=True)
    sb.config(command=txt.yview)

    if kind.lower() in ("script", "code"):
        hsb = tk.Scrollbar(body, orient="horizontal", bg="#1e293b", troughcolor="#0f172a")
        hsb.pack(fill="x")
        txt.config(xscrollcommand=hsb.set)
        hsb.config(command=txt.xview)

    txt.insert("1.0", content)

    # Bottom action bar
    bar = tk.Frame(body, bg="#0b0f19")
    bar.pack(fill="x", pady=(10, 0))

    btn_cfg = dict(relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=5, cursor="hand2")
    copy_btn_var = tk.StringVar(value="Copy All")

    def do_copy() -> None:
        current = txt.get("1.0", "end-1c")
        win.clipboard_clear()
        win.clipboard_append(current)
        win.update()
        copy_btn_var.set("Copied ✓")
        copy_btn.config(bg="#16a34a")
        win.after(1800, lambda: (copy_btn_var.set("Copy All"), copy_btn.config(bg="#2563eb")))

    def do_save() -> None:
        current = txt.get("1.0", "end-1c")
        path = filedialog.asksaveasfilename(
            parent=win,
            title="Save Output",
            defaultextension=style["ext"],
            filetypes=[("Markdown / Text", "*.md *.txt"), ("Python / Scripts", "*.py *.ps1 *.js *.ts"), ("All Files", "*.*")],
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(current)

    pinned = [True]
    pin_var = tk.StringVar(value="Pin: ON")

    def toggle_pin() -> None:
        pinned[0] = not pinned[0]
        win.attributes("-topmost", pinned[0])
        pin_var.set("Pin: ON" if pinned[0] else "Pin: OFF")
        pin_btn.config(bg="#1e293b" if pinned[0] else "#334155")

    copy_btn = tk.Button(bar, textvariable=copy_btn_var, command=do_copy, bg="#2563eb", fg="#ffffff", **btn_cfg)
    copy_btn.pack(side="left", padx=(0, 6))

    tk.Button(bar, text="Save As...", command=do_save, bg="#1e293b", fg="#e2e8f0", **btn_cfg).pack(side="left", padx=(0, 6))

    pin_btn = tk.Button(bar, textvariable=pin_var, command=toggle_pin, bg="#1e293b", fg="#38bdf8", **btn_cfg)
    pin_btn.pack(side="left")

    tk.Button(bar, text="Close (Esc)", command=win.destroy, bg="#374151", fg="#f8fafc", **btn_cfg).pack(side="right")
    win.bind("<Escape>", lambda _e: win.destroy())
    win.bind("<Control-c>", lambda _e: None)  # keep native selection copy intact

    win.lift()
    win.focus_force()
    if standalone:
        win.mainloop()
    return win


def main() -> None:
    parser = argparse.ArgumentParser(description="Open SkyPilot copyable output popup window.")
    parser.add_argument("--title", default="SkyPilot Output")
    parser.add_argument("--kind", default="summary", choices=["summary", "script", "code", "notes"])
    parser.add_argument("--file", default="", help="Read content from a UTF-8 file (deleted if --cleanup)")
    parser.add_argument("--text", default="", help="Inline text content")
    parser.add_argument("--cleanup", action="store_true", help="Remove --file after reading")
    args = parser.parse_args()

    if args.file and os.path.exists(args.file):
        with open(args.file, "r", encoding="utf-8") as f:
            content = f.read()
        if args.cleanup:
            try:
                os.remove(args.file)
            except OSError:
                pass
    elif args.text:
        content = args.text
    else:
        content = sys.stdin.read()

    open_output_popup(None, args.title, content, args.kind)


if __name__ == "__main__":
    main()
