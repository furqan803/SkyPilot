r"""Graphical Setup & Settings Wizard for non-technical Windows users.

Stores settings in `%USERPROFILE%\.config\freefall\skypilot-settings.json` (zero PowerShell
or config file editing needed) with a built-in "Test Connection" button and clickable API key guide.
"""

from __future__ import annotations

import json
import os
import re
import threading
import tkinter as tk
from tkinter import ttk
import urllib.request
import webbrowser

DATA_DIR = os.environ.get("SKYPILOT_DATA_DIR") or os.path.join(os.path.expanduser("~"), ".config", "freefall")
SETTINGS_PATH = os.path.join(DATA_DIR, "skypilot-settings.json")
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_SETTINGS = {
    "app_name": "SkyPilot",
    "gemini_api_key": "",
    "openai_api_key": "",
    "live_model": "gemini-live:gemini-4-live",
    "grounder_model": "gemini:gemini-3.1-flash-lite",
    "use_custom_grounder": False,
    "custom_base_url": "https://openrouter.ai/api/v1",
    "custom_api_key": "",
    "custom_model": "",
    "mouse_speed": "normal",
    "safe_confirm": True,
}


def _import_legacy_ps1() -> dict:
    """One-time migration from existing model-config.ps1 so returning users keep their key."""
    found: dict = {}
    for p in (os.path.join(REPO_DIR, "model-config.ps1"), os.path.join(DATA_DIR, "model-config.ps1")):
        if not os.path.exists(p):
            continue
        try:
            with open(p, "r", encoding="utf-8") as f:
                txt = f.read()
            mapping = {
                "APP_NAME": "app_name",
                "GEMINI_API_KEY": "gemini_api_key",
                "OPENAI_API_KEY": "openai_api_key",
                "LIVE_MODEL": "live_model",
                "GROUNDER_MODEL": "grounder_model",
                "CUSTOM_BASE_URL": "custom_base_url",
                "CUSTOM_API_KEY": "custom_api_key",
                "CUSTOM_MODEL": "custom_model",
                "MOUSE_SPEED": "mouse_speed",
            }
            for ps_var, key in mapping.items():
                m = re.search(rf'^\${ps_var}\s*=\s*"([^"]*)"', txt, re.MULTILINE)
                if m and m.group(1) and not m.group(1).startswith("YOUR_"):
                    found[key] = m.group(1)
            if found:
                break
        except Exception:
            pass
    return found


def load_settings() -> dict:
    data = dict(DEFAULT_SETTINGS)
    if os.path.exists(SETTINGS_PATH):
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                data.update(saved)
        except Exception:
            pass
    else:
        legacy = _import_legacy_ps1()
        if legacy:
            data.update(legacy)
    # Env overrides if explicitly provided
    if os.environ.get("GEMINI_API_KEY") and not data.get("gemini_api_key"):
        data["gemini_api_key"] = os.environ["GEMINI_API_KEY"]
    if os.environ.get("OPENAI_API_KEY") and not data.get("openai_api_key"):
        data["openai_api_key"] = os.environ["OPENAI_API_KEY"]
    return data


def save_settings(data: dict) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def apply_settings_to_env(data: dict) -> None:
    if data.get("gemini_api_key"):
        os.environ["GEMINI_API_KEY"] = data["gemini_api_key"].strip()
    if data.get("openai_api_key"):
        os.environ["OPENAI_API_KEY"] = data["openai_api_key"].strip()
    os.environ["SKYPILOT_NAME"] = (data.get("app_name") or "SkyPilot").strip()
    os.environ["SKYPILOT_SPEED"] = (data.get("mouse_speed") or "normal").lower()
    os.environ["SKYPILOT_CONFIRM"] = "1" if data.get("safe_confirm", True) else "0"
    os.environ["FREEFALL_HUD_LIVE"] = (data.get("live_model") or "gemini-live:gemini-4-live").strip()
    if data.get("use_custom_grounder") and data.get("custom_base_url") and data.get("custom_model"):
        os.environ["FREEFALL_OPENAI_COMPATIBLE_BASE_URL"] = data["custom_base_url"].strip().rstrip("/")
        os.environ["OPENAI_COMPATIBLE_API_KEY"] = (data.get("custom_api_key") or "").strip()
        os.environ["FREEFALL_HUD_GROUNDER"] = f"openai-compatible:{data['custom_model'].strip()}"
    else:
        os.environ["FREEFALL_HUD_GROUNDER"] = (data.get("grounder_model") or "gemini:gemini-3.1-flash-lite").strip()


def has_valid_key(data: dict) -> bool:
    live = (data.get("live_model") or "").lower()
    if live.startswith("openai"):
        return bool((data.get("openai_api_key") or "").strip())
    return bool((data.get("gemini_api_key") or "").strip())


def open_settings_dialog(parent: tk.Misc | None = None, on_saved=None) -> dict | None:
    """Open a friendly dark-glass Setup / Settings window for non-technical users."""
    current = load_settings()
    result_box: list[dict | None] = [None]

    standalone = parent is None
    win = tk.Tk() if standalone else tk.Toplevel(parent)
    win.title("SkyPilot — Setup & Settings")
    win.configure(bg="#0b0f19")
    win.attributes("-topmost", True)
    win.resizable(False, False)

    w, h = 580, 620
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    win.geometry(f"{w}x{h}+{max(40, (sw - w)//2)}+{max(40, (sh - h)//2)}")

    border = tk.Frame(win, bg="#38bdf8", padx=1, pady=1)
    border.pack(fill="both", expand=True)
    body = tk.Frame(border, bg="#0b0f19", padx=20, pady=16)
    body.pack(fill="both", expand=True)

    tk.Label(body, text="SkyPilot Settings", fg="#38bdf8", bg="#0b0f19", font=("Segoe UI", 15, "bold")).pack(anchor="w")
    tk.Label(
        body,
        text="Paste your API key below — no terminal or coding needed. Settings are saved locally on your PC.",
        fg="#94a3b8", bg="#0b0f19", font=("Segoe UI", 9),
    ).pack(anchor="w", pady=(2, 12))

    def field_row(label: str, default: str, show: str = "", help_link: tuple[str, str] | None = None) -> tk.StringVar:
        hdr = tk.Frame(body, bg="#0b0f19")
        hdr.pack(fill="x", pady=(6, 2))
        tk.Label(hdr, text=label, fg="#e2e8f0", bg="#0b0f19", font=("Segoe UI", 9, "bold")).pack(side="left")
        if help_link:
            lbl, url = help_link
            lnk = tk.Label(hdr, text=lbl, fg="#38bdf8", bg="#0b0f19", font=("Segoe UI", 8, "underline"), cursor="hand2")
            lnk.pack(side="right")
            lnk.bind("<Button-1>", lambda _e, u=url: webbrowser.open(u))
        var = tk.StringVar(value=default)
        ent = tk.Entry(body, textvariable=var, show=show, bg="#1e293b", fg="#f8fafc", insertbackground="#38bdf8", relief="flat", font=("Segoe UI", 10))
        ent.pack(fill="x", ipady=5)
        return var

    app_name_v = field_row("Assistant Name", current.get("app_name", "SkyPilot"))
    gem_key_v = field_row(
        "Google Gemini API Key (Required for Gemini 4 Live)",
        current.get("gemini_api_key", ""),
        show="•",
        help_link=("Get a free Gemini key →", "https://aistudio.google.com/apikey"),
    )

    # Live model selector
    tk.Label(body, text="Realtime Live Voice + Video Model", fg="#e2e8f0", bg="#0b0f19", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(8, 2))
    live_v = tk.StringVar(value=current.get("live_model", "gemini-live:gemini-4-live"))
    live_box = ttk.Combobox(
        body,
        textvariable=live_v,
        values=[
            "gemini-live:gemini-4-live",
            "gemini-live:gemini-3.1-flash-live-preview",
            "openai-realtime:gpt-realtime",
        ],
        font=("Segoe UI", 10),
    )
    live_box.pack(fill="x", ipady=3)

    # Speed & Safety row
    opt_row = tk.Frame(body, bg="#0b0f19")
    opt_row.pack(fill="x", pady=(10, 4))
    tk.Label(opt_row, text="Cursor Speed:", fg="#e2e8f0", bg="#0b0f19", font=("Segoe UI", 9, "bold")).pack(side="left")
    speed_v = tk.StringVar(value=current.get("mouse_speed", "normal"))
    for sp in ("fast", "normal", "slow"):
        tk.Radiobutton(
            opt_row, text=sp.title(), variable=speed_v, value=sp,
            bg="#0b0f19", fg="#cbd5e1", selectcolor="#1e293b", activebackground="#0b0f19", activeforeground="#38bdf8",
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(8, 4))

    safe_v = tk.BooleanVar(value=bool(current.get("safe_confirm", True)))
    tk.Checkbutton(
        body,
        text="Ask Allow / Deny confirmation before sensitive actions (payments, deletes, logins, Alt+F4)",
        variable=safe_v,
        bg="#0b0f19", fg="#fef3c7", selectcolor="#1e293b", activebackground="#0b0f19", activeforeground="#fef3c7",
        font=("Segoe UI", 8, "bold"),
    ).pack(anchor="w", pady=(6, 4))

    # Optional Custom Model section
    custom_chk_v = tk.BooleanVar(value=bool(current.get("use_custom_grounder", False)))
    tk.Checkbutton(
        body,
        text="Use Custom OpenAI-Compatible Model for visual UI grounding (OpenRouter, Ollama, LM Studio, etc.)",
        variable=custom_chk_v,
        bg="#0b0f19", fg="#38bdf8", selectcolor="#1e293b", activebackground="#0b0f19", activeforeground="#38bdf8",
        font=("Segoe UI", 8, "bold"),
    ).pack(anchor="w", pady=(8, 2))

    c_url_v = field_row("Custom Base URL (ends with /v1)", current.get("custom_base_url", "https://openrouter.ai/api/v1"))
    c_key_v = field_row("Custom API Key", current.get("custom_api_key", ""), show="•")
    c_mod_v = field_row("Custom Model Name", current.get("custom_model", ""))

    status_var = tk.StringVar(value="")
    status_lbl = tk.Label(body, textvariable=status_var, fg="#22c55e", bg="#0b0f19", font=("Segoe UI", 9, "bold"))
    status_lbl.pack(anchor="w", pady=(8, 4))

    def collect() -> dict:
        return {
            "app_name": app_name_v.get().strip() or "SkyPilot",
            "gemini_api_key": gem_key_v.get().strip(),
            "openai_api_key": current.get("openai_api_key", ""),
            "live_model": live_v.get().strip() or "gemini-live:gemini-4-live",
            "grounder_model": current.get("grounder_model", "gemini:gemini-3.1-flash-lite"),
            "use_custom_grounder": bool(custom_chk_v.get()),
            "custom_base_url": c_url_v.get().strip(),
            "custom_api_key": c_key_v.get().strip(),
            "custom_model": c_mod_v.get().strip(),
            "mouse_speed": speed_v.get().strip() or "normal",
            "safe_confirm": bool(safe_v.get()),
        }

    def do_test() -> None:
        key = gem_key_v.get().strip()
        if not key:
            status_lbl.config(fg="#ef4444")
            status_var.set("Please paste your Gemini API key first.")
            return
        status_lbl.config(fg="#38bdf8")
        status_var.set("Testing Gemini API key...")

        def worker():
            try:
                req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models?key={key}&pageSize=5")
                with urllib.request.urlopen(req, timeout=8) as resp:
                    if resp.status == 200:
                        win.after(0, lambda: (status_lbl.config(fg="#22c55e"), status_var.set("Connection OK! Ready to launch SkyPilot.")))
                        return
            except Exception as exc:
                msg = str(exc)[:70]
                win.after(0, lambda m=msg: (status_lbl.config(fg="#ef4444"), status_var.set(f"Key check failed: {m}")))

        threading.Thread(target=worker, daemon=True).start()

    def do_save() -> None:
        data = collect()
        if not has_valid_key(data):
            status_lbl.config(fg="#ef4444")
            status_var.set("Please enter your Gemini API key before saving.")
            return
        save_settings(data)
        apply_settings_to_env(data)
        result_box[0] = data
        if on_saved:
            on_saved(data)
        win.destroy()

    bar = tk.Frame(body, bg="#0b0f19")
    bar.pack(fill="x", pady=(10, 0))
    btn_cfg = dict(relief="flat", font=("Segoe UI", 9, "bold"), padx=14, pady=6, cursor="hand2")
    tk.Button(bar, text="Test Key", command=do_test, bg="#1e293b", fg="#38bdf8", **btn_cfg).pack(side="left")
    tk.Button(bar, text="Save & Start SkyPilot", command=do_save, bg="#16a34a", fg="#ffffff", **btn_cfg).pack(side="right")
    if not standalone:
        tk.Button(bar, text="Cancel", command=win.destroy, bg="#374151", fg="#f8fafc", **btn_cfg).pack(side="right", padx=(0, 8))

    win.lift()
    win.focus_force()
    if standalone:
        win.mainloop()
    return result_box[0]
