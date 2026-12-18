r"""Graphical First-Run Permissions & Multi-Provider Settings Wizard for SkyPilot on Windows.

Supports:
- First-run Access & Permissions Consent (Screen, Microphone, OS Control, Folder Organizer, Safety Gate)
  with live hardware checks and 1-click Windows Privacy settings links
- Multi-Provider API Keys: Google Gemini, OpenAI, OpenRouter, and Custom OpenAI-Compatible API
  (Base URL + Model Name + API Key)
- Real live "Test" buttons for EVERY provider (Gemini, OpenAI, OpenRouter, and Custom BaseURL+Model+Key)
- Persistent Speed Mode (Fast / Normal / Slow) and Cursor Mode (Shared vs Follow) saved automatically
  to `%USERPROFILE%\.config\freefall\skypilot-settings.json`
"""

from __future__ import annotations

import json
import os
import re
import threading
import tkinter as tk
from tkinter import ttk
import urllib.error
import urllib.request
import webbrowser

from .updater import apply_update, check_for_updates

DATA_DIR = os.environ.get("SKYPILOT_DATA_DIR") or os.path.join(os.path.expanduser("~"), ".config", "freefall")
SETTINGS_PATH = os.path.join(DATA_DIR, "skypilot-settings.json")
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PROVIDERS = ("gemini", "openai", "openrouter", "custom")

DEFAULT_SETTINGS = {
    "app_name": "SkyPilot",
    "active_provider": "gemini",  # "gemini" | "openai" | "openrouter" | "custom"
    # API keys (stored locally only, never committed)
    "gemini_api_key": "",
    "openai_api_key": "",
    "openrouter_api_key": "",
    # Provider models
    "live_model": "gemini-live:gemini-4-live",
    "openai_model": "openai-realtime:gpt-realtime",
    "openrouter_model": "google/gemini-3.1-flash-lite",
    "grounder_model": "gemini:gemini-3.1-flash-lite",
    # Custom OpenAI-compatible API (Base URL + Model + Key)
    "custom_base_url": "https://api.openai.com/v1",
    "custom_api_key": "",
    "custom_model": "",
    "use_custom_grounder": False,
    "allow_cleartext_http": False,
    # Behavior & Cursor Sharing
    "mouse_speed": "normal",     # "fast" | "normal" | "slow"
    "cursor_mode": "shared",     # "shared" (user keeps cursor) | "follow" (smooth glide, yields on user move)
    "safe_confirm": True,
    # Explicit user-granted permissions (first-run consent)
    "permissions_granted": False,
    "perm_screen": True,
    "perm_mic": True,
    "perm_control": True,
    "perm_files": True,
}


def _import_legacy_ps1() -> dict:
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
                "OPENROUTER_API_KEY": "openrouter_api_key",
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
    for env_k, key in (
        ("GEMINI_API_KEY", "gemini_api_key"),
        ("OPENAI_API_KEY", "openai_api_key"),
        ("OPENROUTER_API_KEY", "openrouter_api_key"),
    ):
        if os.environ.get(env_k) and not data.get(key):
            data[key] = os.environ[env_k]
    return data


def save_settings(data: dict) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def update_setting_field(key: str, value) -> dict:
    """Quickly persist a single setting (e.g. mouse_speed or cursor_mode) from the floating HUD."""
    data = load_settings()
    data[key] = value
    save_settings(data)
    return data


def apply_settings_to_env(data: dict) -> None:
    if data.get("gemini_api_key"):
        os.environ["GEMINI_API_KEY"] = str(data["gemini_api_key"]).strip()
    if data.get("openai_api_key"):
        os.environ["OPENAI_API_KEY"] = str(data["openai_api_key"]).strip()
    if data.get("openrouter_api_key"):
        os.environ["OPENROUTER_API_KEY"] = str(data["openrouter_api_key"]).strip()

    os.environ["SKYPILOT_NAME"] = (data.get("app_name") or "SkyPilot").strip()
    os.environ["SKYPILOT_PROVIDER"] = (data.get("active_provider") or "gemini").strip().lower()
    os.environ["SKYPILOT_SPEED"] = (data.get("mouse_speed") or "normal").lower()
    os.environ["SKYPILOT_CURSOR_MODE"] = (data.get("cursor_mode") or "shared").lower()
    os.environ["SKYPILOT_CONFIRM"] = "1" if data.get("safe_confirm", True) else "0"

    prov = os.environ["SKYPILOT_PROVIDER"]
    if prov == "openai":
        os.environ["FREEFALL_HUD_LIVE"] = (data.get("openai_model") or "openai-realtime:gpt-realtime").strip()
    else:
        os.environ["FREEFALL_HUD_LIVE"] = (data.get("live_model") or "gemini-live:gemini-4-live").strip()

    if data.get("custom_base_url"):
        os.environ["FREEFALL_OPENAI_COMPATIBLE_BASE_URL"] = str(data["custom_base_url"]).strip().rstrip("/")
    if data.get("custom_api_key"):
        os.environ["OPENAI_COMPATIBLE_API_KEY"] = str(data["custom_api_key"]).strip()
    if data.get("allow_cleartext_http"):
        os.environ["FREEFALL_ALLOW_CLEARTEXT_BASE_URL"] = "1"

    if prov == "custom" and data.get("custom_model"):
        os.environ["FREEFALL_HUD_GROUNDER"] = f"openai-compatible:{data['custom_model'].strip()}"
    elif prov == "openrouter" and data.get("openrouter_model"):
        os.environ["FREEFALL_HUD_GROUNDER"] = f"openrouter:{data['openrouter_model'].strip()}"
    elif data.get("use_custom_grounder") and data.get("custom_base_url") and data.get("custom_model"):
        os.environ["FREEFALL_HUD_GROUNDER"] = f"openai-compatible:{data['custom_model'].strip()}"
    elif prov == "openai" and data.get("openai_api_key"):
        os.environ["FREEFALL_HUD_GROUNDER"] = "openai:gpt-4o-mini"
    else:
        os.environ["FREEFALL_HUD_GROUNDER"] = (data.get("grounder_model") or "gemini:gemini-3.1-flash-lite").strip()


def has_valid_key(data: dict) -> bool:
    prov = (data.get("active_provider") or "gemini").strip().lower()
    if prov == "gemini":
        return bool((data.get("gemini_api_key") or "").strip())
    if prov == "openai":
        return bool((data.get("openai_api_key") or "").strip())
    if prov == "openrouter":
        return bool((data.get("openrouter_api_key") or "").strip() and (data.get("openrouter_model") or "").strip())
    if prov == "custom":
        return bool((data.get("custom_base_url") or "").strip() and (data.get("custom_model") or "").strip())
    return False


def test_provider_connection(
    provider: str,
    *,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> tuple[bool, str]:
    """Perform a live lightweight API check for Gemini, OpenAI, OpenRouter, or any Custom OpenAI-compatible server."""
    prov = (provider or "").strip().lower()
    key = (api_key or "").strip()
    mod = (model or "").strip()
    url = (base_url or "").strip().rstrip("/")

    try:
        if prov == "gemini":
            if not key:
                return False, "Paste your Gemini API key first."
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models?key={key}&pageSize=5")
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    return True, "Gemini API key verified OK!"
            return False, "Unexpected response from Gemini API."

        if prov == "openai":
            if not key:
                return False, "Paste your OpenAI API key first."
            req = urllib.request.Request(
                "https://api.openai.com/v1/models",
                headers={"Authorization": f"Bearer {key}"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    return True, "OpenAI API key verified OK!"
            return False, "Unexpected response from OpenAI API."

        if prov == "openrouter":
            if not key:
                return False, "Paste your OpenRouter API key first."
            target_model = mod or "google/gemini-3.1-flash-lite"
            payload = json.dumps({
                "model": target_model,
                "messages": [{"role": "user", "content": "Reply with OK"}],
                "max_tokens": 8,
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://openrouter.ai/api/v1/chat/completions",
                data=payload,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=14) as resp:
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
                reply = ((body.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()
                return True, f"OpenRouter OK ({target_model}): {reply[:30] or 'connected'}"

        if prov == "custom":
            if not url or not mod:
                return False, "Enter both Custom Base URL and Model Name."
            endpoint = url if url.endswith("/chat/completions") else f"{url}/chat/completions"
            payload = json.dumps({
                "model": mod,
                "messages": [{"role": "user", "content": "Reply with OK"}],
                "max_tokens": 8,
            }).encode("utf-8")
            headers = {"Content-Type": "application/json"}
            if key:
                headers["Authorization"] = f"Bearer {key}"
            req = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=14) as resp:
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
                reply = ((body.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()
                return True, f"Custom API OK ({mod}): {reply[:32] or 'connected'}"

        return False, f"Unknown provider '{provider}'."
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:110].replace("\n", " ")
        except Exception:
            pass
        return False, f"HTTP {exc.code}: {detail or exc.reason}"
    except Exception as exc:
        return False, f"Connection failed: {str(exc)[:100]}"


def _probe_hardware_permissions() -> dict[str, str]:
    info = {"screen": "Ready", "mic": "Not checked"}
    try:
        import mss
        with mss.MSS() as sct:
            mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            info["screen"] = f"OK ({mon['width']}x{mon['height']})"
    except Exception:
        info["screen"] = "Display available"
    try:
        import sounddevice as sd
        dev = sd.query_devices(kind="input")
        info["mic"] = f"OK ({dev['name'][:28]})"
    except Exception:
        info["mic"] = "Check Windows Mic Privacy"
    return info


def _make_scrollable_tab(parent: tk.Misc) -> tk.Frame:
    """Create a vertically scrollable tab container so content never clips on high-DPI displays."""
    outer = tk.Frame(parent, bg="#0b0f19")
    canvas = tk.Canvas(outer, bg="#0b0f19", highlightthickness=0)
    sb = tk.Scrollbar(outer, orient="vertical", command=canvas.yview, bg="#1e293b", troughcolor="#0b0f19")
    inner = tk.Frame(canvas, bg="#0b0f19", padx=16, pady=12)
    win_id = canvas.create_window((0, 0), window=inner, anchor="nw")

    def _on_inner_cfg(_e=None):
        canvas.configure(scrollregion=canvas.bbox("all"))

    def _on_canvas_cfg(event):
        canvas.itemconfigure(win_id, width=event.width)

    inner.bind("<Configure>", _on_inner_cfg)
    canvas.bind("<Configure>", _on_canvas_cfg)
    canvas.configure(yscrollcommand=sb.set)

    # Mousewheel support inside tab
    def _on_wheel(event):
        canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    canvas.bind("<Enter>", lambda _e: canvas.bind_all("<MouseWheel>", _on_wheel))
    canvas.bind("<Leave>", lambda _e: canvas.unbind_all("<MouseWheel>"))

    sb.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    outer._inner = inner  # type: ignore[attr-defined]
    return outer


def open_settings_dialog(parent: tk.Misc | None = None, on_saved=None, first_run: bool = False) -> dict | None:
    """Open a responsive, resizable, maximizable SkyPilot Settings + Access Consent dialog.

    Packs the status banner and Save/Cancel footer FIRST (`side="bottom"`) so they are
    guaranteed 100% visible at any Windows DPI scaling (100%–200%) or screen resolution.
    """
    current = load_settings()
    result_box: list[dict | None] = [None]
    hw = _probe_hardware_permissions()

    standalone = parent is None
    win = tk.Tk() if standalone else tk.Toplevel(parent)
    win.title("SkyPilot — Setup, Permissions & AI Providers")
    win.configure(bg="#0b0f19")
    win.attributes("-topmost", True)
    win.resizable(True, True)  # Enable full resize & Windows Maximize button!

    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    w = min(940, max(760, sw - 120))
    h = min(760, max(620, sh - 100))
    win.geometry(f"{w}x{h}+{max(20, (sw - w)//2)}+{max(20, (sh - h)//2)}")
    win.minsize(700, 540)

    style = ttk.Style(win)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("TNotebook", background="#0b0f19", borderwidth=0)
    style.configure("TNotebook.Tab", background="#1e293b", foreground="#cbd5e1", padding=(16, 8), font=("Segoe UI", 9, "bold"))
    style.map("TNotebook.Tab", background=[("selected", "#2563eb")], foreground=[("selected", "#ffffff")])

    border = tk.Frame(win, bg="#38bdf8", padx=1, pady=1)
    border.pack(fill="both", expand=True)
    body = tk.Frame(border, bg="#0b0f19", padx=18, pady=14)
    body.pack(fill="both", expand=True)

    # --- 1. HEADER (Top) ---
    hdr_row = tk.Frame(body, bg="#0b0f19")
    hdr_row.pack(side="top", fill="x", pady=(0, 8))

    hdr_left = tk.Frame(hdr_row, bg="#0b0f19")
    hdr_left.pack(side="left", fill="x", expand=True)
    tk.Label(hdr_left, text="SkyPilot Setup & Settings", fg="#38bdf8", bg="#0b0f19", font=("Segoe UI", 14, "bold")).pack(anchor="w")
    tk.Label(
        hdr_left,
        text="Configure Gemini, OpenAI, OpenRouter, or any Custom API (Base URL + Model + Key), test connections live, and manage permissions.",
        fg="#94a3b8", bg="#0b0f19", font=("Segoe UI", 8), anchor="w", justify="left", wraplength=660,
    ).pack(anchor="w", pady=(2, 0))

    is_max = [False]
    max_btn_var = tk.StringVar(value="Full Screen")

    def toggle_maximize() -> None:
        is_max[0] = not is_max[0]
        try:
            win.state("zoomed" if is_max[0] else "normal")
        except Exception:
            if is_max[0]:
                win.geometry(f"{sw}x{sh - 40}+0+0")
            else:
                win.geometry(f"{w}x{h}+{max(20, (sw - w)//2)}+{max(20, (sh - h)//2)}")
        max_btn_var.set("Restore Size" if is_max[0] else "Full Screen")

    hdr_btns = tk.Frame(hdr_row, bg="#0b0f19")
    hdr_btns.pack(side="right", anchor="n")

    upd_state = ["check"]  # "check" | "install"
    upd_btn_var = tk.StringVar(value="Check Update")

    def on_update_click() -> None:
        if upd_state[0] == "check":
            set_banner("testing", "Checking GitHub for the latest SkyPilot update...")

            def _chk():
                info = check_for_updates()
                if not info.get("ok"):
                    win.after(0, lambda: set_banner("error", f"Update check failed: {info.get('error')}"))
                elif info.get("up_to_date"):
                    win.after(0, lambda: set_banner("ok", f"UP TO DATE ✓  You already have the latest version ({info['remote_sha']})!"))
                else:
                    msg = f"NEW UPDATE AVAILABLE ({info['remote_sha']}): {info['message']} — Click 'Install Update' above!"

                    def _ready():
                        upd_state[0] = "install"
                        upd_btn_var.set("Install Update")
                        upd_btn.config(bg="#16a34a", fg="#ffffff")
                        set_banner("info", msg)

                    win.after(0, _ready)

            threading.Thread(target=_chk, daemon=True).start()
        else:
            set_banner("testing", "Downloading & applying update in-place (preserving your API keys & settings)...")

            def _apply():
                res = apply_update()
                if res.get("ok"):
                    def _done():
                        upd_state[0] = "check"
                        upd_btn_var.set("Check Update")
                        upd_btn.config(bg="#1e293b", fg="#22c55e")
                        set_banner("ok", f"UPDATED ✓  {res.get('message')} Close & relaunch SkyPilot to use new features!")

                    win.after(0, _done)
                else:
                    win.after(0, lambda: set_banner("error", f"Update failed: {res.get('error')}"))

            threading.Thread(target=_apply, daemon=True).start()

    upd_btn = tk.Button(
        hdr_btns, textvariable=upd_btn_var, command=on_update_click,
        bg="#1e293b", fg="#22c55e", relief="flat", font=("Segoe UI", 8, "bold"), padx=10, pady=5, cursor="hand2",
    )
    upd_btn.pack(side="left", padx=(0, 6))

    tk.Button(
        hdr_btns, textvariable=max_btn_var, command=toggle_maximize,
        bg="#1e293b", fg="#38bdf8", relief="flat", font=("Segoe UI", 8, "bold"), padx=10, pady=5, cursor="hand2",
    ).pack(side="left")

    # --- 2. PINNED FOOTER (Bottom — packed BEFORE notebook so NEVER clipped!) ---
    footer = tk.Frame(body, bg="#0b0f19")
    footer.pack(side="bottom", fill="x", pady=(10, 0))

    # High-contrast Connection Status Card (shows Connected / Testing / Failed unmistakably!)
    status_card = tk.Frame(footer, bg="#111827", padx=12, pady=8, highlightbackground="#1e293b", highlightthickness=1)
    status_card.pack(fill="x", pady=(0, 8))
    status_dot_var = tk.StringVar(value="●")
    status_dot = tk.Label(status_card, textvariable=status_dot_var, fg="#64748b", bg="#111827", font=("Segoe UI", 11, "bold"))
    status_dot.pack(side="left", padx=(0, 8))
    status_var = tk.StringVar(value="Ready — click Test next to any API key to verify connection, then click Save.")
    status_lbl = tk.Label(
        status_card, textvariable=status_var, fg="#cbd5e1", bg="#111827",
        font=("Segoe UI", 9, "bold"), anchor="w", justify="left", wraplength=740,
    )
    status_lbl.pack(side="left", fill="x", expand=True)

    btn_bar = tk.Frame(footer, bg="#0b0f19")
    btn_bar.pack(fill="x")

    # --- 3. SCROLLABLE NOTEBOOK (Middle — expands cleanly to fill remaining space) ---
    nb = ttk.Notebook(body)
    nb.pack(side="top", fill="both", expand=True)

    tab_keys_wrap = _make_scrollable_tab(nb)
    tab_custom_wrap = _make_scrollable_tab(nb)
    tab_ctrl_wrap = _make_scrollable_tab(nb)
    tab_perm_wrap = _make_scrollable_tab(nb)

    tab_keys = tab_keys_wrap._inner      # type: ignore[attr-defined]
    tab_custom = tab_custom_wrap._inner  # type: ignore[attr-defined]
    tab_ctrl = tab_ctrl_wrap._inner      # type: ignore[attr-defined]
    tab_perm = tab_perm_wrap._inner      # type: ignore[attr-defined]

    nb.add(tab_keys_wrap, text="1. AI Providers")
    nb.add(tab_custom_wrap, text="2. Custom API")
    nb.add(tab_ctrl_wrap, text="3. Speed & Cursor")
    nb.add(tab_perm_wrap, text="4. Access & Safety")
    if first_run and not current.get("permissions_granted"):
        nb.select(tab_perm_wrap)

    def set_banner(state: str, msg: str) -> None:
        """Update the prominent connection status card (`testing`, `ok`, `error`, `info`)."""
        palette = {
            "testing": ("#0c4a6e", "#38bdf8", "#e0f2fe"),
            "ok":      ("#052e16", "#22c55e", "#dcfce7"),
            "error":   ("#450a0a", "#ef4444", "#fee2e2"),
            "info":    ("#111827", "#38bdf8", "#cbd5e1"),
        }
        bg, accent, fg = palette.get(state, palette["info"])
        status_card.config(bg=bg, highlightbackground=accent)
        status_dot.config(bg=bg, fg=accent)
        status_lbl.config(bg=bg, fg=fg)
        status_var.set(msg)

    custom_inline_var = tk.StringVar(value="")
    custom_inline_lbl: list[tk.Label] = []

    def run_async_test(provider: str, key_fn, url_fn=None, mod_fn=None) -> None:
        set_banner("testing", f"Testing {provider.upper()} connection... please wait")
        if provider == "custom" and custom_inline_lbl:
            custom_inline_lbl[0].config(fg="#38bdf8")
            custom_inline_var.set("● Testing Custom API connection...")

        def worker():
            ok, msg = test_provider_connection(
                provider,
                api_key=key_fn(),
                base_url=url_fn() if url_fn else "",
                model=mod_fn() if mod_fn else "",
            )
            st = "ok" if ok else "error"
            prefix = "CONNECTED ✓  " if ok else "NOT CONNECTED ✗  "

            def apply():
                set_banner(st, f"{prefix}{msg}")
                if provider == "custom" and custom_inline_lbl:
                    custom_inline_lbl[0].config(fg="#22c55e" if ok else "#ef4444")
                    custom_inline_var.set(f"{prefix}{msg}")

            win.after(0, apply)

        threading.Thread(target=worker, daemon=True).start()

    def make_entry(parent_f, label: str, default: str, secret: bool = False, link: tuple[str, str] | None = None, test_cb=None):
        hdr = tk.Frame(parent_f, bg="#0b0f19")
        hdr.pack(fill="x", pady=(8, 2))
        tk.Label(hdr, text=label, fg="#e2e8f0", bg="#0b0f19", font=("Segoe UI", 9, "bold")).pack(side="left")
        if link:
            lnk = tk.Label(hdr, text=link[0], fg="#38bdf8", bg="#0b0f19", font=("Segoe UI", 8, "underline"), cursor="hand2")
            lnk.pack(side="right")
            lnk.bind("<Button-1>", lambda _e, u=link[1]: webbrowser.open(u))
        row = tk.Frame(parent_f, bg="#0b0f19")
        row.pack(fill="x")
        var = tk.StringVar(value=default)
        ent = tk.Entry(row, textvariable=var, show="•" if secret else "", bg="#1e293b", fg="#f8fafc", insertbackground="#38bdf8", relief="flat", font=("Segoe UI", 10))
        ent.pack(side="left", fill="x", expand=True, ipady=5)
        if secret:
            shown = [False]

            def toggle_show():
                shown[0] = not shown[0]
                ent.config(show="" if shown[0] else "•")
                eye_btn.config(text="Hide" if shown[0] else "Show")

            eye_btn = tk.Button(
                row, text="Show", command=toggle_show, bg="#1e293b", fg="#94a3b8",
                relief="flat", font=("Segoe UI", 8), padx=8, pady=5, cursor="hand2"
            )
            eye_btn.pack(side="left", padx=(4, 0))
        if test_cb:
            tk.Button(
                row, text="Test Connection", command=test_cb, bg="#2563eb", fg="#ffffff",
                relief="flat", font=("Segoe UI", 8, "bold"), padx=10, pady=5, cursor="hand2"
            ).pack(side="left", padx=(6, 0))
        return var

    # --- TAB 1: AI Providers ---
    tk.Label(tab_keys, text="Active AI Provider (choose which one SkyPilot runs on):", fg="#38bdf8", bg="#0b0f19", font=("Segoe UI", 9, "bold")).pack(anchor="w")
    prov_v = tk.StringVar(value=current.get("active_provider", "gemini"))
    pr_row = tk.Frame(tab_keys, bg="#0b0f19")
    pr_row.pack(fill="x", pady=(4, 8))
    for val, lbl in (
        ("gemini", "Google Gemini (Live)"),
        ("openai", "OpenAI (Live)"),
        ("openrouter", "OpenRouter"),
        ("custom", "Custom API (Tab 2)"),
    ):
        tk.Radiobutton(
            pr_row, text=lbl, variable=prov_v, value=val,
            bg="#0b0f19", fg="#f1f5f9", selectcolor="#1e293b", activebackground="#0b0f19", activeforeground="#38bdf8",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left", padx=(0, 12))

    gem_key_v = make_entry(
        tab_keys, "Google Gemini API Key", current.get("gemini_api_key", ""), secret=True,
        link=("Get free key →", "https://aistudio.google.com/apikey"),
        test_cb=lambda: run_async_test("gemini", lambda: gem_key_v.get()),
    )
    tk.Label(tab_keys, text="Gemini Live Model:", fg="#94a3b8", bg="#0b0f19", font=("Segoe UI", 8)).pack(anchor="w", pady=(4, 1))
    live_v = tk.StringVar(value=current.get("live_model", "gemini-live:gemini-4-live"))
    ttk.Combobox(
        tab_keys, textvariable=live_v,
        values=["gemini-live:gemini-4-live", "gemini-live:gemini-3.1-flash-live-preview"],
        font=("Segoe UI", 9),
    ).pack(fill="x", ipady=2)

    oai_key_v = make_entry(
        tab_keys, "OpenAI API Key", current.get("openai_api_key", ""), secret=True,
        link=("Get OpenAI key →", "https://platform.openai.com/api-keys"),
        test_cb=lambda: run_async_test("openai", lambda: oai_key_v.get()),
    )
    oai_mod_v = make_entry(tab_keys, "OpenAI Model (Realtime)", current.get("openai_model", "openai-realtime:gpt-realtime"))

    or_key_v = make_entry(
        tab_keys, "OpenRouter API Key", current.get("openrouter_api_key", ""), secret=True,
        link=("Get OpenRouter key →", "https://openrouter.ai/keys"),
        test_cb=lambda: run_async_test("openrouter", lambda: or_key_v.get(), mod_fn=lambda: or_mod_v.get()),
    )
    or_mod_v = make_entry(tab_keys, "OpenRouter Model Name (e.g. anthropic/claude-sonnet-4, openai/gpt-4o)", current.get("openrouter_model", "google/gemini-3.1-flash-lite"))

    # --- TAB 2: Custom OpenAI-Compatible API ---
    tk.Label(
        tab_custom,
        text="Connect ANY custom model (Ollama, LM Studio, vLLM, Groq, DeepSeek, LiteLLM, or private OpenAI-compatible server).\nClick 'Test Custom API' below to verify it connects, then click 'Use Custom API & Save'!",
        fg="#94a3b8", bg="#0b0f19", font=("Segoe UI", 9), justify="left", wraplength=680,
    ).pack(anchor="w", pady=(0, 6))

    c_url_v = make_entry(tab_custom, "Custom Base URL (ends with /v1)", current.get("custom_base_url", "https://api.openai.com/v1"))
    c_mod_v = make_entry(tab_custom, "Custom Model Name", current.get("custom_model", ""))
    c_key_v = make_entry(tab_custom, "Custom API Key (leave blank for local Ollama / LM Studio)", current.get("custom_api_key", ""), secret=True)

    c_ground_v = tk.BooleanVar(value=bool(current.get("use_custom_grounder", False)))
    tk.Checkbutton(
        tab_custom, text="Also use this Custom Model for visual UI clicking when running Gemini Live",
        variable=c_ground_v, bg="#0b0f19", fg="#38bdf8", selectcolor="#1e293b",
        activebackground="#0b0f19", activeforeground="#38bdf8", font=("Segoe UI", 9),
    ).pack(anchor="w", pady=(10, 4))

    c_http_v = tk.BooleanVar(value=bool(current.get("allow_cleartext_http", False)))
    tk.Checkbutton(
        tab_custom, text="Allow non-HTTPS http:// on another LAN computer (not needed for localhost or https://)",
        variable=c_http_v, bg="#0b0f19", fg="#94a3b8", selectcolor="#1e293b",
        activebackground="#0b0f19", activeforeground="#cbd5e1", font=("Segoe UI", 8),
    ).pack(anchor="w", pady=(2, 10))

    c_btn_row = tk.Frame(tab_custom, bg="#0b0f19")
    c_btn_row.pack(fill="x", pady=(6, 4))
    tk.Button(
        c_btn_row,
        text="Test Custom API (Base URL + Model + Key)",
        command=lambda: run_async_test("custom", lambda: c_key_v.get(), url_fn=lambda: c_url_v.get(), mod_fn=lambda: c_mod_v.get()),
        bg="#2563eb", fg="#ffffff", relief="flat", font=("Segoe UI", 9, "bold"), padx=14, pady=7, cursor="hand2",
    ).pack(side="left")

    def activate_custom_and_save() -> None:
        prov_v.set("custom")
        do_save()

    tk.Button(
        c_btn_row,
        text="Use Custom API & Save",
        command=activate_custom_and_save,
        bg="#16a34a", fg="#ffffff", relief="flat", font=("Segoe UI", 9, "bold"), padx=14, pady=7, cursor="hand2",
    ).pack(side="left", padx=(10, 0))

    c_res_lbl = tk.Label(tab_custom, textvariable=custom_inline_var, fg="#22c55e", bg="#0b0f19", font=("Segoe UI", 9, "bold"), wraplength=680, justify="left")
    c_res_lbl.pack(anchor="w", pady=(8, 0))
    custom_inline_lbl.append(c_res_lbl)

    # --- TAB 3: Speed, Cursor Sharing & Assistant Name ---
    app_name_v = make_entry(tab_ctrl, "Assistant Name", current.get("app_name", "SkyPilot"))

    tk.Label(tab_ctrl, text="Cursor & Typing Speed (auto-saved whenever you switch on HUD or here):", fg="#e2e8f0", bg="#0b0f19", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(14, 4))
    speed_v = tk.StringVar(value=current.get("mouse_speed", "normal"))
    sp_row = tk.Frame(tab_ctrl, bg="#0b0f19")
    sp_row.pack(fill="x")
    for sp, desc in (("fast", "Fast (Blazing)"), ("normal", "Normal (Smooth)"), ("slow", "Slow (Easy to watch)")):
        tk.Radiobutton(
            sp_row, text=desc, variable=speed_v, value=sp,
            bg="#0b0f19", fg="#f1f5f9", selectcolor="#1e293b", activebackground="#0b0f19", activeforeground="#38bdf8",
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(0, 14))

    tk.Label(tab_ctrl, text="Cooperative Cursor Mode (Use your mouse while SkyPilot works):", fg="#e2e8f0", bg="#0b0f19", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(16, 4))
    cursor_v = tk.StringVar(value=current.get("cursor_mode", "shared"))
    for val, desc in (
        ("shared", "Shared Cursor (Recommended) — SkyPilot flashes a glowing ring, clicks/scrolls, and immediately returns your mouse so you keep working freely!"),
        ("follow", "Visible Glide — Watch your cursor glide smoothly to every target; immediately pauses & yields control whenever you move your mouse."),
    ):
        tk.Radiobutton(
            tab_ctrl, text=desc, variable=cursor_v, value=val, wraplength=660, justify="left",
            bg="#0b0f19", fg="#cbd5e1", selectcolor="#1e293b", activebackground="#0b0f19", activeforeground="#38bdf8",
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=5)

    # --- TAB 4: Access & Safety Permissions ---
    tk.Label(
        tab_perm,
        text="Review and grant access permissions for SkyPilot on Windows.\nYou stay in complete control and can change these anytime in Settings.",
        fg="#cbd5e1", bg="#0b0f19", font=("Segoe UI", 9), justify="left",
    ).pack(anchor="w", pady=(0, 8))

    p_screen_v = tk.BooleanVar(value=bool(current.get("perm_screen", True)))
    p_mic_v = tk.BooleanVar(value=bool(current.get("perm_mic", True)))
    p_ctrl_v = tk.BooleanVar(value=bool(current.get("perm_control", True)))
    p_files_v = tk.BooleanVar(value=bool(current.get("perm_files", True)))
    safe_v = tk.BooleanVar(value=bool(current.get("safe_confirm", True)))

    def perm_card(var, title: str, detail: str, badge: str, win_uri: str = ""):
        card = tk.Frame(tab_perm, bg="#111827", padx=10, pady=8)
        card.pack(fill="x", pady=4)
        top = tk.Frame(card, bg="#111827")
        top.pack(fill="x")
        tk.Checkbutton(
            top, text=title, variable=var, bg="#111827", fg="#f8fafc", selectcolor="#1e293b",
            activebackground="#111827", activeforeground="#38bdf8", font=("Segoe UI", 9, "bold"),
        ).pack(side="left")
        tk.Label(top, text=badge, fg="#22c55e", bg="#111827", font=("Segoe UI", 8, "bold")).pack(side="right")
        bot = tk.Frame(card, bg="#111827")
        bot.pack(fill="x", padx=(22, 0))
        tk.Label(bot, text=detail, fg="#94a3b8", bg="#111827", font=("Segoe UI", 8), anchor="w").pack(side="left")
        if win_uri:
            lnk = tk.Label(bot, text="Windows Privacy →", fg="#38bdf8", bg="#111827", font=("Segoe UI", 8, "underline"), cursor="hand2")
            lnk.pack(side="right")
            lnk.bind("<Button-1>", lambda _e, u=win_uri: os.startfile(u))  # type: ignore[attr-defined]

    perm_card(p_screen_v, "Allow Live Screen Monitoring", "Streams your desktop frames live so SkyPilot sees what you see.", hw["screen"])
    perm_card(p_mic_v, "Allow Microphone & Voice Interaction", "Streams your voice for hands-free control (Ctrl+Space mutes anytime).", hw["mic"], "ms-settings:privacy-microphone")
    perm_card(p_ctrl_v, "Allow Mouse & Keyboard Navigation", "Clicks, scrolls, drags, and types cleanly (always yields to your mouse).", "Cooperative")
    perm_card(p_files_v, "Allow Safe Folder Organizer (with Undo)", "Organizes Downloads/Desktop into subfolders; never deletes files.", "Undoable")
    perm_card(safe_v, "Sensitive Action Safety Confirmation Gate", "Asks Allow / Deny before payments, deletes, logins, sending, or Alt+F4.", "Recommended")

    def collect() -> dict:
        return {
            "app_name": app_name_v.get().strip() or "SkyPilot",
            "active_provider": prov_v.get().strip().lower() or "gemini",
            "gemini_api_key": gem_key_v.get().strip(),
            "openai_api_key": oai_key_v.get().strip(),
            "openrouter_api_key": or_key_v.get().strip(),
            "live_model": live_v.get().strip() or "gemini-live:gemini-4-live",
            "openai_model": oai_mod_v.get().strip() or "openai-realtime:gpt-realtime",
            "openrouter_model": or_mod_v.get().strip() or "google/gemini-3.1-flash-lite",
            "grounder_model": current.get("grounder_model", "gemini:gemini-3.1-flash-lite"),
            "custom_base_url": c_url_v.get().strip(),
            "custom_api_key": c_key_v.get().strip(),
            "custom_model": c_mod_v.get().strip(),
            "use_custom_grounder": bool(c_ground_v.get()),
            "allow_cleartext_http": bool(c_http_v.get()),
            "mouse_speed": speed_v.get().strip().lower() or "normal",
            "cursor_mode": cursor_v.get().strip().lower() or "shared",
            "safe_confirm": bool(safe_v.get()),
            "permissions_granted": True,
            "perm_screen": bool(p_screen_v.get()),
            "perm_mic": bool(p_mic_v.get()),
            "perm_control": bool(p_ctrl_v.get()),
            "perm_files": bool(p_files_v.get()),
        }

    def do_save() -> None:
        data = collect()
        if not has_valid_key(data):
            set_banner("error", f"Missing credentials for active provider '{data['active_provider']}'. Please enter your API key (or Base URL + Model) first.")
            nb.select(tab_custom_wrap if data["active_provider"] == "custom" else tab_keys_wrap)
            return
        save_settings(data)
        apply_settings_to_env(data)
        result_box[0] = data
        if on_saved:
            on_saved(data)
        set_banner("ok", "SAVED ✓  Settings saved and applied live!")
        win.after(350, win.destroy)

    btn_cfg = dict(relief="flat", font=("Segoe UI", 9, "bold"), padx=16, pady=7, cursor="hand2")
    tk.Button(
        btn_bar,
        text="Test Active Provider",
        command=lambda: (
            run_async_test("gemini", lambda: gem_key_v.get()) if prov_v.get() == "gemini" else
            run_async_test("openai", lambda: oai_key_v.get()) if prov_v.get() == "openai" else
            run_async_test("openrouter", lambda: or_key_v.get(), mod_fn=lambda: or_mod_v.get()) if prov_v.get() == "openrouter" else
            run_async_test("custom", lambda: c_key_v.get(), url_fn=lambda: c_url_v.get(), mod_fn=lambda: c_mod_v.get())
        ),
        bg="#1e293b", fg="#38bdf8", **btn_cfg,
    ).pack(side="left")

    tk.Button(btn_bar, text="Save & Apply Settings", command=do_save, bg="#16a34a", fg="#ffffff", **btn_cfg).pack(side="right")
    if not standalone:
        tk.Button(btn_bar, text="Cancel", command=win.destroy, bg="#374151", fg="#f8fafc", **btn_cfg).pack(side="right", padx=(0, 8))

    win.lift()
    win.focus_force()
    if standalone:
        win.mainloop()
    return result_box[0]
