"""SkyPilot main realtime application — Skydive-style floating glass HUD, live audio/video WebSocket loop,
custom-styled overlay text, live animated drawing, wake-word mode, folder organizer, login handoff,
multi-task memory, hard safety guardrails, and dedicated copyable summary/script popups.
"""

from __future__ import annotations

import asyncio
import base64
from collections import deque
import ctypes
from ctypes import wintypes
import json
import os
import queue
import re
import subprocess
import threading
import time
import tkinter as tk
import traceback
from typing import Any
import urllib.request

import sounddevice as sd

from freefall.act.executor import Executor
from freefall.act.windows import (
    INPUT,
    KEYEVENTF_KEYUP,
    KEYEVENTF_UNICODE,
    MOUSEEVENTF_HWHEEL,
    MOUSEEVENTF_LEFTDOWN,
    MOUSEEVENTF_LEFTUP,
    MOUSEEVENTF_WHEEL,
    WHEEL_DELTA,
    WindowsBackend,
    _key_input,
    _mouse_input,
)
from freefall.capture.backends import MSSBackend
from freefall.capture.capturer import Capturer
from freefall.capture.displays import list_displays
from freefall.capture.gate import ChangeGate
from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.commands import Rejected, parse_line
from freefall.config import load_config
from freefall.live import make_backend
from freefall.live.agent import REF, REF_VERBS, _VERB, voiced
from freefall.live.resolve import Found, ProviderGrounder, Resolver
from freefall.types import Frame, ToolSpec

from .memory import TaskMemory
from .organizer import organize_folder, undo_last_organize
from .overlay import ScreenOverlay
from .popup import open_output_popup
from .safety import detect_hard_blocked_action, detect_sensitive_action, frame_to_screen, normalize_command_line
from .settings_ui import (
    apply_settings_to_env,
    has_valid_key,
    load_settings,
    open_settings_dialog,
    update_setting_field,
)
from .voice_stt import pcm_rms, select_stt_backend_label, speak_windows_tts, transcribe_pcm_smart
from .win_knowledge import WINDOWS_OS_MASTERY_GUIDE, run_windows_feature
from .windows_control import SPEED_PROFILES, WIN_APP_ALIASES, enum_visible_windows, focus_hwnd, get_cursor_pos

MIC_RATE = 16000
MIC_BLOCK = 1600  # 100 ms chunks
SPK_RATE = 24000

MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
VK_SPACE = 0x20
WM_HOTKEY = 0x0312
HOTKEY_ID = 1

DATA_DIR = os.environ.get("SKYPILOT_DATA_DIR") or os.path.join(os.path.expanduser("~"), ".config", "freefall")
LOG_PATH = os.path.join(DATA_DIR, "skydive.log")
TASKS_PATH = os.path.join(DATA_DIR, "tasks.json")
UNDO_ORG_PATH = os.path.join(DATA_DIR, "last_organize_undo.json")

SKYPILOT_TOOLS = [
    ToolSpec(
        "act",
        'Run Windows desktop actions in order at realtime speed! '
        'FASTEST PATH (0 extra latency): write direct coordinates on the 0-1000 screen grid from the live video feed: '
        'click 500 250, double 300 400, right 500 500, drag 200 300 700 550, scroll 500 500 0 -6 (negative DY=DOWN, positive DY=UP), '
        'scroll down 6, scroll up 6, type "text", press KEY (enter, ctrl+l, ctrl+t, alt+tab), open "App or URL", wait 250. '
        'Only use @"description" if a tiny UI icon is unclear and needs extra visual lookup.',
        {
            "type": "object",
            "properties": {
                "lines": {"type": "array", "items": {"type": "string"}, "description": "One command per item."}
            },
            "required": ["lines"],
        },
    ),
    ToolSpec(
        "windows_feature",
        'Instantly open ANY Windows 10/11 Settings page, snap/maximize/minimize windows, control volume/media, or launch Windows system tools in <50ms! '
        'Settings: wifi, bluetooth, vpn, display, night light, dark mode, wallpaper, taskbar, sound, microphone, camera, battery, power, storage, apps, default apps, startup, update, defender, privacy, time, language, keyboard, mouse, printers, about. '
        'Actions: maximize, minimize, restore, snap_left, snap_right, show_desktop, task_view, new_desktop, next_desktop, prev_desktop, task_manager, snip, clipboard_history, emoji, quick_settings, notifications_center, explorer, open_downloads, open_desktop, open_documents, volume_up, volume_down, volume_mute, play_pause, next_track, prev_track.',
        {
            "type": "object",
            "properties": {
                "feature": {"type": "string", "description": 'Windows feature or Settings name, e.g. "wifi", "dark mode", "snap_left", "volume_up", "task_manager"'},
                "value": {"type": "string", "description": "Optional count for volume_up/volume_down (e.g. '5')"},
            },
            "required": ["feature"],
        },
    ),
    ToolSpec(
        "find",
        "Locate a visible UI element by description. Returns a ref (t1, t2...) and coordinates.",
        {"type": "object", "properties": {"target": {"type": "string"}}, "required": ["target"]},
    ),
    ToolSpec(
        "list_windows",
        "List all currently open Windows desktop apps/windows so you can switch between them accurately.",
        {"type": "object", "properties": {}},
    ),
    ToolSpec(
        "switch_window",
        'Instantly bring an already-open window to the front by app or title substring (e.g. "CapCut", "Chrome", "YouTube", "Paint", "PowerPoint"). Also returns saved task notes for that app.',
        {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    ),
    ToolSpec(
        "task",
        "Multi-task completion & memory manager. For ANY multi-step instruction, register all steps with op='start' and steps=[...]. "
        "Mark steps done with completed_step='...' as you finish each one. NEVER stop halfway — finish ALL remaining steps, and when switching between concurrent apps (e.g. CapCut + Chrome/YouTube), update status='background' so you resume right where you left off!",
        {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["start", "update", "switch", "list", "done", "clear"]},
                "app": {"type": "string"},
                "title": {"type": "string"},
                "step": {"type": "string"},
                "steps": {"type": "array", "items": {"type": "string"}, "description": "Full ordered checklist of steps to complete"},
                "completed_step": {"type": "string", "description": "Step just finished"},
                "status": {"type": "string", "enum": ["active", "background", "paused", "done"]},
            },
            "required": ["op"],
        },
    ),
    ToolSpec(
        "organize_folder",
        'Fast, safe local folder organizer (e.g. "Downloads", "Desktop", "Documents", or any path). '
        "Moves loose files into tidy category subfolders (Images, Videos, Audio, Documents, Archives, Installers, Code, Other) in under 1 second without deleting anything. Supports undo!",
        {
            "type": "object",
            "properties": {
                "folder": {"type": "string", "description": 'Folder shortcut ("Downloads", "Desktop", "Documents") or full path'},
                "undo": {"type": "boolean", "description": "Set true to undo the last organize operation"},
                "dry_run": {"type": "boolean", "description": "Preview counts without moving files"},
            },
            "required": ["folder"],
        },
    ),
    ToolSpec(
        "set_wake_word",
        'Enable or disable Wake-Word / Conversation Guard mode (e.g. when the user says "I am talking to the camera right now, only wake up when I call you Sparsh"). '
        'Pass a name like "Sparsh" to require that wake word, or "" to return to always-listening.',
        {
            "type": "object",
            "properties": {
                "wake_word": {"type": "string", "description": 'Wake name (e.g. "Sparsh"), or empty string "" to disable'}
            },
            "required": ["wake_word"],
        },
    ),
    ToolSpec(
        "request_user_handoff",
        'Pause and show a friendly "Your Turn" banner on the HUD whenever the user must log in, enter a password/OTP/bank credential, solve a CAPTCHA, or review a payment page. '
        "Waits until the user clicks Resume (or says they finished), then returns so you can continue the workflow.",
        {
            "type": "object",
            "properties": {
                "reason": {"type": "string", "description": 'Message shown to user, e.g. "Please log in to Pinterest and click Resume when ready."'}
            },
            "required": ["reason"],
        },
    ),
    ToolSpec(
        "confirm",
        "Ask the user for explicit approval on the floating Allow/Deny bar BEFORE doing any sensitive action (payments, purchases, deleting files, sending messages/emails, submitting forms, closing unsaved work).",
        {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "Plain-English description of the sensitive action"},
            },
            "required": ["action"],
        },
    ),
    ToolSpec(
        "say",
        'Show a short on-screen text card (supports custom text color & background when the user asks e.g. "write that in red").',
        {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "color": {"type": "string", "description": 'Optional text color: "red", "green", "cyan", "yellow", "white", or "#hex"'},
                "bg": {"type": "string", "description": 'Optional background color: "dark", "black", "blue", or "#hex"'},
            },
            "required": ["text"],
        },
    ),
    ToolSpec(
        "set_overlay_style",
        'Persistently change the on-screen text card styling when the user asks (e.g. "write in red", "bigger text", "dark blue background").',
        {
            "type": "object",
            "properties": {
                "text_color": {"type": "string"},
                "bg_color": {"type": "string"},
                "border_color": {"type": "string"},
                "font_size": {"type": "integer"},
            },
        },
    ),
    ToolSpec(
        "show_output",
        "Open a dedicated copyable popup window whenever the user asks for a summary, script, code, outline, email draft, or structured notes so they can easily view, copy with 1 click, or save the full text.",
        {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "content": {"type": "string"},
                "kind": {"type": "string", "enum": ["summary", "script", "code", "notes"]},
            },
            "required": ["title", "content"],
        },
    ),
    ToolSpec(
        "draw",
        'Draw UI annotations on the transparent click-through screen overlay: circle @"target" 36, arrow 100 100 @"target", '
        'step 1 @"target" "Click here", label @"target" "Note", answer "text", clear.',
        {
            "type": "object",
            "properties": {
                "lines": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["lines"],
        },
    ),
    ToolSpec(
        "draw_scene",
        "Draw an animated, artistic illustration or diagram directly on the screen overlay (stroke-by-stroke in real time — e.g. stick figures, camera, YouTube icon, sun, flowcharts, mind maps). "
        "All coordinates use a 0..1000 normalized artboard.",
        {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": 'Title at the top of the sketch, e.g. "A Life in Motion"'},
                "elements": {
                    "type": "array",
                    "description": "Ordered list of drawing primitives animated one-by-one.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "type": {"type": "string", "enum": ["circle", "oval", "rect", "line", "arrow", "polyline", "polygon", "star", "text", "title"]},
                            "x": {"type": "number"},
                            "y": {"type": "number"},
                            "r": {"type": "number"},
                            "ry": {"type": "number"},
                            "x1": {"type": "number"},
                            "y1": {"type": "number"},
                            "x2": {"type": "number"},
                            "y2": {"type": "number"},
                            "points": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
                            "text": {"type": "string"},
                            "color": {"type": "string"},
                            "fill": {"type": "string"},
                            "width": {"type": "integer"},
                            "size": {"type": "integer"},
                            "smooth": {"type": "boolean"},
                        },
                        "required": ["type"],
                    },
                },
            },
            "required": ["title", "elements"],
        },
    ),
]


def build_system_prompt(app_name: str, tasks_summary: str, wake_word: str = "") -> str:
    wake_rule = (
        f'\n- WAKE-WORD MODE IS ACTIVE ("{wake_word}"): The user may be talking to a camera or another person. '
        f'ONLY respond or act when they address you as "{wake_word}" (or clearly talk directly to you). Otherwise stay completely silent.'
        if wake_word
        else '\n- Wake-word mode is OFF (respond normally). If the user says "I am talking to the camera/someone else, only wake up when I call you <Name>", call `set_wake_word(wake_word="<Name>")` and stay quiet until addressed by that name!'
    )
    return f"""You are {app_name}, an ultra-fast Skydive-style realtime voice, screen, and multi-task desktop copilot on the user's Windows PC. You hear the user live and watch their desktop continuously (~1 fps; newest frame is current).

Core capabilities & rules:
1. TRUE LIVE STREAMING SPEED (NO SLOW SCREENSHOT LOOPS):
   - You receive a LIVE video stream of the entire Windows screen continuously (plus a fresh frame immediately after every action).
   - For maximum Skydive speed, write DIRECT 0-1000 normalized screen coordinates (`click 500 250`, `drag 200 300 700 500`, `scroll 500 500 0 -6`) directly from what you see in the live video feed — ZERO extra lookup delay! Use `@"element"` only for tiny/ambiguous buttons.
   - Start acting immediately as soon as intent is clear. Keep spoken replies crisp (1 short sentence) and never read coordinates aloud.
2. COMPLETE EVERY INSTRUCTION END-TO-END (MULTI-STEP + MULTI-TASK):
   - When the user gives a multi-step instruction ("open Chrome, go to YouTube, search for X, and play the first video"), ALWAYS register the checklist via `task(op="start", app="...", title="...", steps=[...])`, execute every step in sequence using fresh live frames, and DO NOT stop until ALL steps are visibly completed on screen (then call `task(op="done", app="...")`)!
   - If the user asks for a second task while Task 1 is in progress ("while CapCut exports, open YouTube"), save Task 1 as `status="background"` with its exact remaining steps, complete Task 2, and proactively remind/resume Task 1 right where it left off!
3. {WINDOWS_OS_MASTERY_GUIDE}
4. SCROLLING & DRAWING:
   - Negative DY scrolls DOWN (`scroll down 6` or `scroll 500 500 0 -6`); positive DY scrolls UP (`scroll up 6`).
   - If the user asks to change text color/style ("write that in red"), call `set_overlay_style(...)` and `say(text=..., color="red")`.
   - If the user asks you to draw a scene/illustration ("draw my life"), call `draw_scene(title="...", elements=[...])` for animated live sketching!
5. FAST FILE & FOLDER ORGANIZING:
   - For Downloads, Desktop, or Documents cleanup, call `organize_folder(folder="Downloads")` (<1 second, with `undo=True` support).
6. LOGIN HANDOFF & HARD SAFETY GUARDRAILS:
   - On login pages, 2FA/OTP prompts, CAPTCHAs, or banking portals: NEVER enter bank passwords/PINs, NEVER make transfers, NEVER bypass security/CAPTCHAs. Call `request_user_handoff(reason="Please log in and click Resume — I will continue afterwards.")`!
   - Before payments, purchases, deletes, sending messages/emails, or closing unsaved work, ALWAYS call `confirm(action="...")` first.
7. SUMMARIES & SCRIPTS (DEDICATED POPUP WINDOW):
   - Whenever the user asks for a summary, video/presentation script, code snippet, email draft, or structured notes, ALWAYS call `show_output(title="...", content="...", kind="summary"|"script"|"code"|"notes")` so it opens in a dedicated copyable popup window!
8. CONVERSATION GUARD / WAKE WORD:{wake_rule}

Currently saved tasks:
{tasks_summary}
"""


def _log(msg: str) -> None:
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def _send_inputs(inputs: list[INPUT]) -> None:
    if not inputs:
        return
    arr = (INPUT * len(inputs))(*inputs)
    ctypes.windll.user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


class SkyPilotApp:
    def __init__(self, settings: dict):
        self.settings = dict(settings)
        apply_settings_to_env(self.settings)

        self.app_name = self.settings.get("app_name") or "SkyPilot"
        self.active_provider = (self.settings.get("active_provider") or "gemini").lower()
        self.live_spec = os.environ.get("FREEFALL_HUD_LIVE", "gemini-live:gemini-4-live")
        self.grounder_spec = os.environ.get("FREEFALL_HUD_GROUNDER", "gemini:gemini-3.1-flash-lite")
        sp = (self.settings.get("mouse_speed") or "normal").lower()
        self.speed_mode = sp if sp in SPEED_PROFILES else "normal"
        cm = (self.settings.get("cursor_mode") or "shared").lower()
        self.cursor_mode = cm if cm in ("shared", "follow") else "shared"
        self.safe_confirm = bool(self.settings.get("safe_confirm", True))
        self.perm_screen = bool(self.settings.get("perm_screen", True))
        self.perm_mic = bool(self.settings.get("perm_mic", True))
        self.perm_control = bool(self.settings.get("perm_control", True))
        self.perm_files = bool(self.settings.get("perm_files", True))
        self.wake_word = ""

        self.cfg = load_config()
        self.clock = SessionClock()
        self.memory = TaskMemory(TASKS_PATH)

        displays = list_displays()
        self.display = next((d for d in displays if d.is_main), displays[0])
        self.ring = FrameRing(size=8)
        self.capturer = Capturer(
            MSSBackend(),
            self.display,
            self.clock,
            self.ring,
            fps=2.0,
            max_edge=1280,
            jpeg_quality=68,
            gate=ChangeGate(threshold=1.5, heartbeat_s=2.0),
        )
        self.win_backend = WindowsBackend()
        self.executor = Executor(self.win_backend, self.clock, live=True)

        grounder = ProviderGrounder(self.grounder_spec, self.cfg) if self.grounder_spec else None
        self.resolver = Resolver(None, grounder, self._latest_frame)
        self.refs: dict[str, Found] = {}

        self.mic_on = self.perm_mic
        self.speaker_on = True
        self._shutdown = threading.Event()
        self._cancel_act = threading.Event()
        self._reconnect = threading.Event()
        self._custom_cmd_q: queue.Queue[str] = queue.Queue(maxsize=20)
        self._custom_busy = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._backend = None
        self._audio_out_q: queue.Queue[bytes] = queue.Queue(maxsize=220)
        self._last_voice_t = 0.0
        self._last_tool_t = 0.0
        self._hotkey_tid: int | None = None
        self._drag_x = 0
        self._drag_y = 0
        self._pulse_phase = 0
        self._dot_base_color = "#eab308"
        self._confirm_fut: asyncio.Future[bool] | None = None
        self._handoff_fut: asyncio.Future[bool] | None = None

        # --- Build Floating Glass HUD ---
        self.root = tk.Tk()
        self.root.title(self.app_name)
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.95)
        self.root.configure(bg="#0b0f19")

        self.overlay = ScreenOverlay(self.root)

        self.border = tk.Frame(self.root, bg="#38bdf8", padx=1, pady=1)
        self.border.pack(fill="both", expand=True)

        self.pill = tk.Frame(self.border, bg="#0b0f19", padx=14, pady=9)
        self.pill.pack(fill="both", expand=True)

        row = tk.Frame(self.pill, bg="#0b0f19")
        row.pack(fill="x")

        self.dot = tk.Canvas(row, width=16, height=16, bg="#0b0f19", highlightthickness=0)
        self.halo_id = self.dot.create_oval(1, 1, 15, 15, outline="#1e3a5f", width=2)
        self.dot_id = self.dot.create_oval(4, 4, 12, 12, fill="#eab308", outline="")
        self.dot.pack(side="left", padx=(0, 8))

        self.brand_lbl = tk.Label(row, text=self.app_name, fg="#38bdf8", bg="#0b0f19", font=("Segoe UI", 10, "bold"))
        self.brand_lbl.pack(side="left", padx=(0, 10))

        self.status_var = tk.StringVar(value="Connecting realtime stream...")
        self.status_lbl = tk.Label(
            row, textvariable=self.status_var, fg="#f1f5f9", bg="#0b0f19",
            font=("Segoe UI", 10), anchor="w", width=34
        )
        self.status_lbl.pack(side="left", fill="x", expand=True)

        btn_cfg = dict(relief="flat", font=("Segoe UI", 8, "bold"), padx=8, pady=4, cursor="hand2")
        self.mic_btn = tk.Button(row, text="Mic ON", command=self.toggle_mic, bg="#16a34a", fg="#ffffff", **btn_cfg)
        self.mic_btn.pack(side="left", padx=(6, 4))

        self.spk_btn = tk.Button(row, text="Voice ON", command=self.toggle_speaker, bg="#2563eb", fg="#ffffff", **btn_cfg)
        self.spk_btn.pack(side="left", padx=(0, 4))

        self.wake_btn = tk.Button(row, text="Wake: Any", command=self.clear_wake_word, bg="#1e293b", fg="#94a3b8", **btn_cfg)
        self.wake_btn.pack(side="left", padx=(0, 4))

        self.spd_btn = tk.Button(
            row, text=f"Speed: {self.speed_mode.title()}", command=self.cycle_speed,
            bg="#1e293b", fg="#cbd5e1", **btn_cfg
        )
        self.spd_btn.pack(side="left", padx=(0, 4))

        self.cur_btn = tk.Button(
            row, text=f"Cursor: {self.cursor_mode.title()}", command=self.toggle_cursor_mode,
            bg="#1e293b", fg="#a5f3fc", **btn_cfg
        )
        self.cur_btn.pack(side="left", padx=(0, 4))

        self.tasks_btn = tk.Button(
            row, text=f"Tasks ({len(self.memory.active_list())})", command=self.toggle_tasks_drawer,
            bg="#1e293b", fg="#38bdf8", **btn_cfg
        )
        self.tasks_btn.pack(side="left", padx=(0, 4))

        self.type_btn = tk.Button(row, text="Type", command=self.toggle_text_box, bg="#1e293b", fg="#e2e8f0", **btn_cfg)
        self.type_btn.pack(side="left", padx=(0, 4))

        self.cfg_btn = tk.Button(row, text="Settings", command=self.open_settings, bg="#1e293b", fg="#cbd5e1", **btn_cfg)
        self.cfg_btn.pack(side="left", padx=(0, 4))

        self.stop_btn = tk.Button(row, text="Stop", command=self.emergency_stop, bg="#991b1b", fg="#fecaca", **btn_cfg)
        self.stop_btn.pack(side="left", padx=(0, 4))

        tk.Button(
            row, text="×", command=self.quit_app, bg="#0b0f19", fg="#94a3b8",
            activebackground="#7f1d1d", activeforeground="#ffffff", relief="flat",
            font=("Segoe UI", 12, "bold"), padx=6, pady=0, cursor="hand2"
        ).pack(side="left")

        self.sub_var = tk.StringVar(value=f"Provider: {self.active_provider}  •  Ctrl+Space toggles Mic  •  Stop clears actions")
        self.sub_lbl = tk.Label(self.pill, textvariable=self.sub_var, fg="#94a3b8", bg="#0b0f19", font=("Segoe UI", 8), anchor="w")
        self.sub_lbl.pack(fill="x", pady=(5, 0))

        # Collapsible Sensitive Action Confirmation Bar
        self.confirm_frame = tk.Frame(self.pill, bg="#451a03", padx=10, pady=8)
        self.confirm_var = tk.StringVar(value="")
        tk.Label(
            self.confirm_frame, textvariable=self.confirm_var, fg="#fef3c7", bg="#451a03",
            font=("Segoe UI", 9, "bold"), anchor="w", wraplength=560, justify="left"
        ).pack(side="left", fill="x", expand=True)
        tk.Button(
            self.confirm_frame, text="Allow", command=lambda: self._resolve_confirm(True),
            bg="#16a34a", fg="#ffffff", relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=3, cursor="hand2"
        ).pack(side="left", padx=(8, 4))
        tk.Button(
            self.confirm_frame, text="Deny", command=lambda: self._resolve_confirm(False),
            bg="#dc2626", fg="#ffffff", relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=3, cursor="hand2"
        ).pack(side="left")

        # Collapsible Login / Human-Handoff Pause & Resume Bar
        self.handoff_frame = tk.Frame(self.pill, bg="#172554", padx=10, pady=8)
        self.handoff_var = tk.StringVar(value="")
        tk.Label(
            self.handoff_frame, textvariable=self.handoff_var, fg="#dbeafe", bg="#172554",
            font=("Segoe UI", 9, "bold"), anchor="w", wraplength=560, justify="left"
        ).pack(side="left", fill="x", expand=True)
        tk.Button(
            self.handoff_frame, text="Resume", command=lambda: self._resolve_handoff(True),
            bg="#2563eb", fg="#ffffff", relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=3, cursor="hand2"
        ).pack(side="left", padx=(8, 4))
        tk.Button(
            self.handoff_frame, text="Cancel", command=lambda: self._resolve_handoff(False),
            bg="#475569", fg="#ffffff", relief="flat", font=("Segoe UI", 9, "bold"), padx=10, pady=3, cursor="hand2"
        ).pack(side="left")

        self.tasks_frame = tk.Frame(self.pill, bg="#111827", padx=10, pady=8)
        self.tasks_visible = False

        self.input_row = tk.Frame(self.pill, bg="#0b0f19")
        self.entry = tk.Entry(
            self.input_row, bg="#1e293b", fg="#f8fafc", insertbackground="#f8fafc",
            relief="flat", font=("Segoe UI", 10)
        )
        self.entry.pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 6))
        self.entry.bind("<Return>", lambda _e: self.submit_typed())
        tk.Button(
            self.input_row, text="Send", command=self.submit_typed,
            bg="#2563eb", fg="#ffffff", relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=4, cursor="hand2"
        ).pack(side="left")
        self._input_visible = False

        for w in (self.pill, row, self.brand_lbl, self.status_lbl, self.sub_lbl, self.dot):
            w.bind("<ButtonPress-1>", self._start_drag)
            w.bind("<B1-Motion>", self._do_drag)

        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        w = self.root.winfo_reqwidth()
        self.root.geometry(f"+{max(20, (sw - w) // 2)}+12")

        self._animate_pulse()
        self.capturer.start()
        threading.Thread(target=self._hotkey_loop, daemon=True).start()
        threading.Thread(target=self._speaker_loop, daemon=True).start()
        threading.Thread(target=self._async_main_thread, daemon=True).start()

    def _animate_pulse(self) -> None:
        if self._shutdown.is_set():
            return
        self._pulse_phase = (self._pulse_phase + 1) % 2
        halo = self._dot_base_color if self._pulse_phase == 0 else "#1e293b"
        try:
            self.dot.itemconfig(self.halo_id, outline=halo)
        except Exception:
            pass
        self.root.after(650, self._animate_pulse)

    def _latest_frame(self) -> Frame | None:
        frames = self.ring.latest(1)
        return frames[-1] if frames else None

    def _to_screen(self, x: int, y: int, *, norm1000: bool = False) -> tuple[int, int]:
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        if norm1000:
            return int(round((max(0, min(1000, x)) / 1000.0) * sw)), int(round((max(0, min(1000, y)) / 1000.0) * sh))
        frame = self._latest_frame()
        if not frame:
            return x, y
        return frame_to_screen(x, y, frame.width, frame.height, sw, sh)

    def open_settings(self) -> None:
        def on_saved(data: dict) -> None:
            self.settings = dict(data)
            apply_settings_to_env(self.settings)
            self.app_name = data.get("app_name") or self.app_name
            self.active_provider = (data.get("active_provider") or "gemini").lower()
            self.live_spec = os.environ.get("FREEFALL_HUD_LIVE", self.live_spec)
            self.grounder_spec = os.environ.get("FREEFALL_HUD_GROUNDER", self.grounder_spec)
            self.speed_mode = data.get("mouse_speed") if data.get("mouse_speed") in SPEED_PROFILES else self.speed_mode
            self.cursor_mode = data.get("cursor_mode") if data.get("cursor_mode") in ("shared", "follow") else self.cursor_mode
            self.safe_confirm = bool(data.get("safe_confirm", True))
            self.perm_screen = bool(data.get("perm_screen", True))
            self.perm_mic = bool(data.get("perm_mic", True))
            self.perm_control = bool(data.get("perm_control", True))
            self.perm_files = bool(data.get("perm_files", True))
            self.cfg = load_config()
            grounder = ProviderGrounder(self.grounder_spec, self.cfg) if self.grounder_spec else None
            self.resolver = Resolver(None, grounder, self._latest_frame)

            self.brand_lbl.config(text=self.app_name)
            self.spd_btn.config(text=f"Speed: {self.speed_mode.title()}")
            self.cur_btn.config(text=f"Cursor: {self.cursor_mode.title()}")
            # Trigger live hot-reload of active provider/model without restarting!
            self._reconnect.set()
            if self._loop and self._backend:
                asyncio.run_coroutine_threadsafe(self._backend.close(), self._loop)
            self._set_status(f"Switched to {self.active_provider.title()}!", "Settings saved & applied live", "#22c55e")

        open_settings_dialog(self.root, on_saved=on_saved)

    def _start_drag(self, event: tk.Event) -> None:
        self._drag_x = event.x_root - self.root.winfo_x()
        self._drag_y = event.y_root - self.root.winfo_y()

    def _do_drag(self, event: tk.Event) -> None:
        self.root.geometry(f"+{event.x_root - self._drag_x}+{event.y_root - self._drag_y}")

    def _ui(self, fn) -> None:
        if not self._shutdown.is_set():
            try:
                self.root.after(0, fn)
            except Exception:
                pass

    def _set_status(self, title: str, sub: str | None = None, color: str | None = None) -> None:
        def apply():
            self.status_var.set(title)
            if sub is not None:
                self.sub_var.set(sub)
            if color is not None:
                self._dot_base_color = color
                self.dot.itemconfig(self.dot_id, fill=color)
                self.border.configure(bg=color if color in ("#ef4444", "#f59e0b", "#38bdf8", "#22c55e", "#a855f7") else "#38bdf8")
        self._ui(apply)

    def _apply_wake_word(self, name: str) -> None:
        self.wake_word = (name or "").strip()

        def apply():
            if self.wake_word:
                self.wake_btn.config(text=f"Wake: {self.wake_word[:12]}", bg="#6b21a8", fg="#f3e8ff")
                self._set_status(f'Wake-word active ("{self.wake_word}")', f'Say "{self.wake_word}" to wake me up (click Wake to reset)', "#a855f7")
            else:
                self.wake_btn.config(text="Wake: Any", bg="#1e293b", fg="#94a3b8")
                self._set_status("Watching & Listening...", "Always listening (no wake word required)", "#22c55e")

        self._ui(apply)

    def clear_wake_word(self) -> None:
        if self.wake_word:
            self._apply_wake_word("")
            if self._loop and self._backend:
                asyncio.run_coroutine_threadsafe(
                    self._backend.send_text("Wake-word mode is now OFF. Respond normally to everything I say."),
                    self._loop,
                )

    def _refresh_tasks_ui(self) -> None:
        def apply():
            act = self.memory.active_list()
            self.tasks_btn.config(text=f"Tasks ({len(act)})")
            if self.tasks_visible:
                self._populate_tasks_drawer()
        self._ui(apply)

    def _populate_tasks_drawer(self) -> None:
        for child in self.tasks_frame.winfo_children():
            child.destroy()
        hdr = tk.Frame(self.tasks_frame, bg="#111827")
        hdr.pack(fill="x", pady=(0, 4))
        tk.Label(hdr, text="Active Multi-Task Memory", fg="#38bdf8", bg="#111827", font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Button(
            hdr, text="Clear All", command=self._clear_tasks, bg="#1f2937", fg="#94a3b8",
            relief="flat", font=("Segoe UI", 8), padx=6, pady=1, cursor="hand2"
        ).pack(side="right")

        act = self.memory.active_list()
        if not act:
            tk.Label(
                self.tasks_frame, text="No active tasks yet. Talk to start juggling tasks across apps!",
                fg="#94a3b8", bg="#111827", font=("Segoe UI", 8), anchor="w"
            ).pack(fill="x")
            return
        for t in reversed(act[-6:]):
            r = tk.Frame(self.tasks_frame, bg="#1e293b", padx=8, pady=4)
            r.pack(fill="x", pady=2)
            badge_col = "#22c55e" if t["status"] == "active" else "#f59e0b"
            tk.Label(r, text=f"[{t['status'].upper()}] {t['app']}", fg=badge_col, bg="#1e293b", font=("Segoe UI", 8, "bold")).pack(side="left", padx=(0, 8))
            tk.Label(r, text=f"{t['title']}  —  {t['step'][:45]}", fg="#e2e8f0", bg="#1e293b", font=("Segoe UI", 8), anchor="w").pack(side="left", fill="x", expand=True)
            app_q = t["app"]
            tk.Button(
                r, text="Switch", command=lambda q=app_q: self._focus_app_from_ui(q),
                bg="#2563eb", fg="#ffffff", relief="flat", font=("Segoe UI", 8), padx=7, pady=1, cursor="hand2"
            ).pack(side="right")

    def _clear_tasks(self) -> None:
        self.memory.clear_all()
        self._refresh_tasks_ui()

    def _focus_app_from_ui(self, app_q: str) -> None:
        wins = enum_visible_windows({self.app_name, "SkyPilot Overlay"})
        q = app_q.lower()
        for hwnd, title in wins:
            if q in title.lower():
                focus_hwnd(hwnd)
                self.memory.switch_to(app_q)
                self._refresh_tasks_ui()
                self._set_status(f"Switched to {app_q}", f"Focused: {title[:55]}", "#38bdf8")
                return

    def toggle_tasks_drawer(self) -> None:
        if self.tasks_visible:
            self.tasks_frame.pack_forget()
            self.tasks_visible = False
        else:
            self._populate_tasks_drawer()
            self.tasks_frame.pack(fill="x", pady=(8, 0))
            self.tasks_visible = True

    def cycle_speed(self) -> None:
        order = ["fast", "normal", "slow"]
        self.speed_mode = order[(order.index(self.speed_mode) + 1) % len(order)]
        self.spd_btn.config(text=f"Speed: {self.speed_mode.title()}")
        update_setting_field("mouse_speed", self.speed_mode)
        self._set_status(f"Speed saved: {self.speed_mode.title()}", "Persisted to settings automatically", "#38bdf8")

    def toggle_cursor_mode(self) -> None:
        self.cursor_mode = "follow" if self.cursor_mode == "shared" else "shared"
        self.cur_btn.config(text=f"Cursor: {self.cursor_mode.title()}")
        update_setting_field("cursor_mode", self.cursor_mode)
        desc = (
            "Shared: your cursor returns immediately after each click so you keep working freely"
            if self.cursor_mode == "shared"
            else "Follow: visible cursor glide (auto-yields if you move your mouse)"
        )
        self._set_status(f"Cursor mode saved: {self.cursor_mode.title()}", desc, "#38bdf8")

    def toggle_mic(self) -> None:
        self.mic_on = not self.mic_on
        if self.mic_on:
            self.mic_btn.config(text="Mic ON", bg="#16a34a")
            self._set_status("Watching & Listening...", color="#22c55e")
        else:
            self.mic_btn.config(text="Mic OFF", bg="#475569")
            self._set_status("Mic Muted  •  Ctrl+Space or Type", color="#64748b")

    def toggle_speaker(self) -> None:
        self.speaker_on = not self.speaker_on
        if self.speaker_on:
            self.spk_btn.config(text="Voice ON", bg="#2563eb")
        else:
            self.spk_btn.config(text="Voice OFF", bg="#475569")
            while not self._audio_out_q.empty():
                try:
                    self._audio_out_q.get_nowait()
                except queue.Empty:
                    break

    def toggle_text_box(self) -> None:
        if self._input_visible:
            self.input_row.pack_forget()
            self._input_visible = False
        else:
            self.input_row.pack(fill="x", pady=(8, 0))
            self._input_visible = True
            self.entry.focus_force()

    def submit_typed(self) -> None:
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, tk.END)
        self.input_row.pack_forget()
        self._input_visible = False
        self._set_status(f'You: "{text[:42]}"', "Sent to assistant...", "#38bdf8")
        if self.active_provider in ("custom", "openrouter"):
            try:
                self._custom_cmd_q.put_nowait(text)
            except queue.Full:
                pass
        elif self._loop and self._backend:
            asyncio.run_coroutine_threadsafe(self._backend.send_text(text), self._loop)

    def emergency_stop(self) -> None:
        self._cancel_act.set()
        self._resolve_confirm(False)
        self._resolve_handoff(False)
        try:
            self.executor.release_all()
        except Exception:
            pass
        self._ui(self.overlay.clear)
        self._set_status("Stopped", "Cleared actions & drawings  •  Ready", "#eab308")

    # --- Confirmation & Login Handoff Gates ---

    def _resolve_confirm(self, approved: bool) -> None:
        self._ui(self.confirm_frame.pack_forget)
        fut = self._confirm_fut
        self._confirm_fut = None
        if fut and self._loop and not fut.done():
            self._loop.call_soon_threadsafe(fut.set_result, approved)

    async def _ask_confirmation(self, desc: str) -> bool:
        if not self.safe_confirm:
            return True
        loop = asyncio.get_running_loop()
        self._confirm_fut = loop.create_future()

        def show():
            self.confirm_var.set(f"⚠ Sensitive action — {desc}   Allow?")
            self.confirm_frame.pack(fill="x", pady=(8, 0))

        self._set_status("Waiting for your confirmation...", desc[:70], "#f59e0b")
        self._ui(show)
        try:
            approved = await asyncio.wait_for(self._confirm_fut, timeout=45.0)
        except asyncio.TimeoutError:
            approved = False
            self._resolve_confirm(False)
        return bool(approved)

    def _resolve_handoff(self, resumed: bool) -> None:
        self._ui(self.handoff_frame.pack_forget)
        fut = self._handoff_fut
        self._handoff_fut = None
        if fut and self._loop and not fut.done():
            self._loop.call_soon_threadsafe(fut.set_result, resumed)

    async def _ask_user_handoff(self, reason: str) -> bool:
        loop = asyncio.get_running_loop()
        self._handoff_fut = loop.create_future()

        def show():
            self.handoff_var.set(f"🔐 Your turn — {reason}")
            self.handoff_frame.pack(fill="x", pady=(8, 0))

        self._set_status("Paused for your input...", reason[:70], "#38bdf8")
        self._ui(show)
        try:
            resumed = await asyncio.wait_for(self._handoff_fut, timeout=300.0)
        except asyncio.TimeoutError:
            resumed = False
            self._resolve_handoff(False)
        return bool(resumed)

    # --- Cooperative Mouse (Shared Cursor / Auto-Yield Glide), Realtime Typing, Scrolling, Drag ---

    async def _smooth_move_screen(self, tx: int, ty: int) -> bool:
        """Move cursor to (tx, ty). Returns False if user manually took over the mouse (yields control!)."""
        user32 = ctypes.windll.user32
        if self.cursor_mode == "shared":
            user32.SetCursorPos(tx, ty)
            await asyncio.sleep(0.01)
            return True

        prof = SPEED_PROFILES[self.speed_mode]
        steps = int(prof["move_steps"])
        dt = float(prof["move_dt"])
        sx, sy = get_cursor_pos()
        expected_x, expected_y = sx, sy
        for i in range(1, steps + 1):
            if self._cancel_act.is_set():
                return False
            # Cooperative cursor check: if the user physically moved their mouse >22px, yield immediately!
            cur_x, cur_y = get_cursor_pos()
            if abs(cur_x - expected_x) > 22 or abs(cur_y - expected_y) > 22:
                self._set_status("You took the cursor — yielded", "Move freely; speak whenever ready", "#f59e0b")
                return False
            t = i / steps
            eased = 1.0 - (1.0 - t) * (1.0 - t)
            nx = int(round(sx + (tx - sx) * eased))
            ny = int(round(sy + (ty - sy) * eased))
            user32.SetCursorPos(nx, ny)
            expected_x, expected_y = nx, ny
            await asyncio.sleep(dt)
        return True

    async def _realtime_type(self, text: str) -> None:
        dt = float(SPEED_PROFILES[self.speed_mode]["type_dt"])
        shown = ""
        for ch in text:
            if self._cancel_act.is_set():
                return
            shown += ch
            if len(shown) % 3 == 0 or len(shown) == len(text):
                self._set_status(f'Typing: "{shown[-36:]}"', "Realtime keyboard input", "#38bdf8")
            units = ch.encode("utf-16-le")
            inputs = []
            for i in range(0, len(units), 2):
                code_unit = units[i] | (units[i + 1] << 8)
                inputs.append(_key_input(scan=code_unit, flags=KEYEVENTF_UNICODE))
                inputs.append(_key_input(scan=code_unit, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
            _send_inputs(inputs)
            await asyncio.sleep(dt)

    async def _smooth_scroll(self, sx: int, sy: int, dx: int, dy: int) -> None:
        saved_pos = get_cursor_pos()
        if not await self._smooth_move_screen(sx, sy):
            return
        await asyncio.sleep(0.025)
        direction = "down" if dy < 0 else ("up" if dy > 0 else ("right" if dx < 0 else "left"))
        self._set_status(f"Scrolling {direction}...", f"At ({sx}, {sy})", "#38bdf8")
        self._ui(lambda: self.overlay.flash_click(sx, sy, f"scroll {direction}"))

        if dy != 0:
            ticks = min(24, max(1, abs(dy)))
            step = WHEEL_DELTA if dy > 0 else -WHEEL_DELTA
            for _ in range(ticks):
                if self._cancel_act.is_set():
                    break
                _send_inputs([_mouse_input(MOUSEEVENTF_WHEEL, data=step)])
                await asyncio.sleep(0.015)
        if dx != 0:
            ticks = min(20, max(1, abs(dx)))
            step = -WHEEL_DELTA if dx > 0 else WHEEL_DELTA
            for _ in range(ticks):
                if self._cancel_act.is_set():
                    break
                _send_inputs([_mouse_input(MOUSEEVENTF_HWHEEL, data=step)])
                await asyncio.sleep(0.015)
        if self.cursor_mode == "shared":
            ctypes.windll.user32.SetCursorPos(saved_pos[0], saved_pos[1])

    async def _smooth_drag(self, x1: int, y1: int, x2: int, y2: int) -> None:
        saved_pos = get_cursor_pos()
        if not await self._smooth_move_screen(x1, y1):
            return
        self._ui(lambda: self.overlay.flash_click(x1, y1, "drag"))
        await asyncio.sleep(0.03)
        _send_inputs([_mouse_input(MOUSEEVENTF_LEFTDOWN)])
        await asyncio.sleep(0.03)
        # Drag smoothly even in shared mode so Paint/PowerPoint registers the stroke
        prev_mode = self.cursor_mode
        self.cursor_mode = "follow"
        try:
            await self._smooth_move_screen(x2, y2)
        finally:
            self.cursor_mode = prev_mode
        await asyncio.sleep(0.03)
        _send_inputs([_mouse_input(MOUSEEVENTF_LEFTUP)])
        self._ui(lambda: self.overlay.flash_click(x2, y2, "drop"))
        if self.cursor_mode == "shared":
            ctypes.windll.user32.SetCursorPos(saved_pos[0], saved_pos[1])

    def _hotkey_loop(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._hotkey_tid = kernel32.GetCurrentThreadId()
        if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_NOREPEAT, VK_SPACE):
            return
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    self._ui(self.toggle_mic)
        finally:
            user32.UnregisterHotKey(None, HOTKEY_ID)

    def _speaker_loop(self) -> None:
        try:
            with sd.RawOutputStream(samplerate=SPK_RATE, channels=1, dtype="int16") as out:
                while not self._shutdown.is_set():
                    try:
                        chunk = self._audio_out_q.get(timeout=0.1)
                    except queue.Empty:
                        continue
                    if self.speaker_on and chunk:
                        out.write(chunk)
        except Exception:
            pass

    def _async_main_thread(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._live_session_loop())
        finally:
            self._loop.close()

    async def _resolve_line(self, line: str) -> tuple[str | None, str | None, str, bool]:
        """Resolve line; returns (resolved, err, label, is_norm1000_grid).
        Direct numeric coordinates from the live video stream use the 0..1000 normalized grid (ZERO extra HTTP call);
        @"target" references resolve to frame pixels via the grounder."""
        frame = self._latest_frame()
        fw = frame.width if frame else 1280
        fh = frame.height if frame else 720
        norm = normalize_command_line(line, fw, fh)
        m_verb = _VERB.match(norm)
        verb = m_verb.group(1).lower() if m_verb else ""
        label = ""
        if "@" not in norm or verb not in (REF_VERBS | {"right"}):
            # Shorthand `scroll down 6` generated frame-pixel coords; direct model coords like `click 500 250` use 0..1000 grid
            was_shorthand = bool(re.match(r"^scroll\s+(down|up)\b", line.strip(), re.IGNORECASE))
            return norm, None, label, (not was_shorthand)

        out = norm
        for match in list(REF.finditer(norm)):
            ref_id = match.group(3)
            if ref_id:
                found = self.refs.get(ref_id)
                label = found.label if found else ref_id
            else:
                target = (match.group(1) or match.group(2) or "").strip()
                label = target
                found = await self.resolver.find(target)
            if not found:
                return None, f"could not locate {match.group(0)}", label, False
            out = out.replace(match.group(0), f"{found.x} {found.y}", 1)
        return out, None, label, False

    async def _push_frame_now(self) -> None:
        """Immediately push the newest desktop frame to the live WebSocket right after an action
        so the model sees the effect instantaneously (~150ms) instead of waiting for the periodic feeder."""
        if not self._backend:
            return
        await asyncio.sleep(0.14)
        frame = self._latest_frame()
        if frame:
            try:
                await self._backend.send_frame(frame)
            except Exception:
                pass

    async def _open_or_focus_windows(self, target: str) -> tuple[bool, str]:
        t = target.strip()
        key = t.lower()
        if t.startswith(("http://", "https://", "ms-settings:")):
            os.startfile(t)  # type: ignore[attr-defined]
            return True, f"opened {t}"

        wins = enum_visible_windows({self.app_name, "SkyPilot Overlay"})
        for hwnd, title in wins:
            if key in title.lower():
                focus_hwnd(hwnd)
                return True, f"focused existing window: {title}"

        launch = WIN_APP_ALIASES.get(key, t)
        try:
            proc = await asyncio.to_thread(
                subprocess.run,
                ["cmd", "/c", "start", "", launch],
                capture_output=True,
                text=True,
                timeout=3,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode == 0:
                return True, f"launched {launch}"
        except Exception as exc:
            _log(f"open_or_focus_windows({t!r}) direct failed: {exc}")

        frame = self._latest_frame()
        for seq in ("press win", "wait 400", f'type "{t}"', "wait 300", "press enter"):
            p = parse_line(seq)
            if p and not isinstance(p, Rejected):
                await self.executor.execute(p, frame)
        return True, f"launched via Start menu: {t}"

    async def _handle_act(self, lines: list[str]) -> dict[str, Any]:
        if not self.perm_control:
            return {"results": ["blocked: Mouse & Keyboard control permission is turned OFF in Settings -> Access & Safety"]}
        self._cancel_act.clear()
        results: list[str] = []
        frame = self._latest_frame()
        _log(f"ACT lines={lines!r}")

        for raw in lines:
            if self._cancel_act.is_set():
                results.append(f"{raw} (stopped)")
                break

            hard_err = detect_hard_blocked_action(raw)
            if hard_err:
                results.append(f"{raw} (blocked: {hard_err})")
                break

            sens = detect_sensitive_action(raw)
            if sens:
                if not await self._ask_confirmation(sens):
                    results.append(f"{raw} (denied by user)")
                    break

            resolved, err, label, is_norm1000 = await self._resolve_line(raw)
            if err or not resolved:
                results.append(f"{raw} (error: {err})")
                break

            if resolved.lower().startswith("right "):
                parts = resolved.split()
                if len(parts) == 3:
                    resolved = f"click {parts[1]} {parts[2]} right"

            parsed = parse_line(resolved)
            if parsed is None:
                results.append(f"{raw} (error: unrecognized syntax)")
                break
            if isinstance(parsed, Rejected):
                results.append(f"{raw} (rejected: {parsed.reason})")
                break

            verb = parsed.verb
            if verb == "open":
                app_name = str(parsed.args.get("text") or parsed.args.get("app") or "").strip()
                self._set_status(f"Opening {app_name}...", "Focusing or launching app", "#38bdf8")
                ok, note = await self._open_or_focus_windows(app_name)
                results.append(f"{resolved} ({'ok: ' + note if ok else 'error: ' + note})")
                await asyncio.sleep(0.35)
                frame = self._latest_frame()
                continue

            if verb == "type":
                await self._realtime_type(str(parsed.args.get("text") or ""))
                results.append(f"{resolved} (ok)")
                frame = self._latest_frame()
                continue

            if verb == "scroll":
                sx, sy = self._to_screen(int(parsed.args["x"]), int(parsed.args["y"]), norm1000=is_norm1000)
                await self._smooth_scroll(sx, sy, int(parsed.args.get("dx", 0)), int(parsed.args.get("dy", 0)))
                results.append(f"{resolved} (ok)")
                frame = self._latest_frame()
                continue

            if verb == "drag":
                sx1, sy1 = self._to_screen(int(parsed.args["x1"]), int(parsed.args["y1"]), norm1000=is_norm1000)
                sx2, sy2 = self._to_screen(int(parsed.args["x2"]), int(parsed.args["y2"]), norm1000=is_norm1000)
                self._set_status("Dragging...", f"({sx1},{sy1}) → ({sx2},{sy2})", "#38bdf8")
                await self._smooth_drag(sx1, sy1, sx2, sy2)
                results.append(f"{resolved} (ok)")
                frame = self._latest_frame()
                continue

            if verb in ("click", "double", "move"):
                sx, sy = self._to_screen(int(parsed.args["x"]), int(parsed.args["y"]), norm1000=is_norm1000)
                self._set_status(f"{verb.title()} {label or f'({sx},{sy})'}", f"→ {resolved}", "#38bdf8")
                saved_pos = get_cursor_pos()
                if not await self._smooth_move_screen(sx, sy):
                    results.append(f"{resolved} (yielded: user moved cursor)")
                    break
                if verb in ("click", "double"):
                    self._ui(lambda x=sx, y=sy, lb=label: self.overlay.flash_click(x, y, lb))
                    if is_norm1000 and frame and frame.width and frame.height:
                        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
                        parsed.args["x"] = int(round((sx / sw) * frame.width))
                        parsed.args["y"] = int(round((sy / sh) * frame.height))
                    res = await self.executor.execute(parsed, frame)
                    if self.cursor_mode == "shared":
                        ctypes.windll.user32.SetCursorPos(saved_pos[0], saved_pos[1])
                    if res.error:
                        results.append(f"{resolved} (error: {res.error})")
                        break
                results.append(f"{resolved} (ok)")
                frame = self._latest_frame()
                continue

            self._set_status("Acting...", f"→ {resolved}", "#38bdf8")
            res = await self.executor.execute(parsed, frame)
            if res.error:
                results.append(f"{resolved} (error: {res.error})")
                break
            results.append(f"{resolved} (ok)")
            frame = self._latest_frame()

        _log(f"ACT results={results!r}")
        await self._push_frame_now()
        return {"results": results, "pending_tasks": self.memory.pending_digest()}

    async def _handle_draw(self, lines: list[str]) -> dict[str, Any]:
        for raw in lines:
            s = raw.strip()
            if s.lower() == "clear":
                self._ui(self.overlay.clear)
                continue
            m_ans = re.match(r'^answer\s+"(.+)"$', s, re.IGNORECASE)
            if m_ans:
                self._ui(lambda t=m_ans.group(1): self.overlay.draw_answer(t))
                continue
            resolved = s
            for match in list(REF.finditer(s)):
                ref_id = match.group(3)
                found = self.refs.get(ref_id) if ref_id else await self.resolver.find((match.group(1) or match.group(2) or "").strip())
                if found:
                    sx, sy = self._to_screen(found.x, found.y)
                    resolved = resolved.replace(match.group(0), f"{sx} {sy}", 1)
            m_cir = re.match(r"^circle\s+(\d+)\s+(\d+)(?:\s+(\d+))?", resolved, re.IGNORECASE)
            if m_cir:
                x, y, r = int(m_cir.group(1)), int(m_cir.group(2)), int(m_cir.group(3) or 36)
                self._ui(lambda x=x, y=y, r=r: self.overlay.draw_circle(x, y, r))
                continue
            m_arr = re.match(r"^arrow\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)", resolved, re.IGNORECASE)
            if m_arr:
                x1, y1, x2, y2 = map(int, m_arr.groups())
                self._ui(lambda a=x1, b=y1, c=x2, d=y2: self.overlay.draw_arrow(a, b, c, d))
                continue
            m_lbl = re.match(r'^label\s+(\d+)\s+(\d+)\s+"(.+)"', resolved, re.IGNORECASE)
            if m_lbl:
                x, y, txt = int(m_lbl.group(1)), int(m_lbl.group(2)), m_lbl.group(3)
                self._ui(lambda x=x, y=y, t=txt: self.overlay.draw_label(x, y, t))
                continue
            m_step = re.match(r'^step\s+(\S+)\s+(\d+)\s+(\d+)\s+"(.+)"', resolved, re.IGNORECASE)
            if m_step:
                num, x, y, txt = m_step.group(1), int(m_step.group(2)), int(m_step.group(3)), m_step.group(4)
                self._ui(lambda x=x, y=y, t=txt, n=num: self.overlay.draw_label(x, y, t, badge=f"#{n}"))
        return {"ok": True}

    async def _handle_tool(self, ev) -> None:
        self._last_tool_t = time.monotonic()
        name = ev.name
        args = ev.args or {}
        try:
            if name == "act":
                result = await self._handle_act(list(args.get("lines") or []))
            elif name == "windows_feature":
                feat = str(args.get("feature") or "")
                val = str(args.get("value") or "")
                self._set_status(f"Windows: {feat}", "Instant OS action", "#38bdf8")
                result = await asyncio.to_thread(run_windows_feature, feat, val)
                await self._push_frame_now()
                result["pending_tasks"] = self.memory.pending_digest()
            elif name == "find":
                target = str(args.get("target") or "")
                found = await self.resolver.find(target)
                if found:
                    ref_id = f"t{len(self.refs) + 1}"
                    self.refs[ref_id] = found
                    result = {"found": True, "ref": ref_id, "x": found.x, "y": found.y, "label": found.label}
                else:
                    result = {"found": False}
            elif name == "list_windows":
                wins = enum_visible_windows({self.app_name, "SkyPilot Overlay"})
                result = {"windows": [title for _h, title in wins[:25]], "tasks": self.memory.active_list()}
            elif name == "switch_window":
                q = str(args.get("query") or "").strip()
                wins = enum_visible_windows({self.app_name, "SkyPilot Overlay"})
                matched = next(((h, t) for h, t in wins if q.lower() in t.lower()), None)
                if matched:
                    focus_hwnd(matched[0])
                    saved = self.memory.switch_to(q)
                    self._refresh_tasks_ui()
                    self._set_status(f"Switched to {q}", matched[1][:65], "#38bdf8")
                    result = {"switched": True, "window": matched[1], "saved_task": saved}
                else:
                    result = {"switched": False, "open_windows": [t for _h, t in wins[:15]]}
            elif name == "task":
                op = str(args.get("op") or "list")
                app = str(args.get("app") or "")
                title = str(args.get("title") or "")
                step = str(args.get("step") or "")
                steps = args.get("steps") if isinstance(args.get("steps"), list) else None
                completed_step = str(args.get("completed_step") or "")
                status = str(args.get("status") or "")
                if op == "start":
                    result = {"ok": True, "task": self.memory.start(app, title, step, steps=steps)}
                elif op == "update":
                    result = {
                        "ok": True,
                        "task": self.memory.update(
                            app, step=step, status=status, title=title, completed_step=completed_step, remaining_steps=steps
                        ),
                    }
                elif op == "switch":
                    result = {"ok": True, "task": self.memory.switch_to(app), "pending_tasks": self.memory.pending_digest()}
                elif op == "done":
                    result = {"ok": True, "task": self.memory.mark_done(app), "pending_tasks": self.memory.pending_digest()}
                elif op == "clear":
                    self.memory.clear_all()
                    result = {"ok": True}
                else:
                    result = {"tasks": self.memory.active_list(), "pending_tasks": self.memory.pending_digest()}
                self._refresh_tasks_ui()
            elif name == "organize_folder":
                if not self.perm_files:
                    result = {"ok": False, "error": "Folder Organizer permission is OFF in Settings -> Access & Safety."}
                else:
                    folder = str(args.get("folder") or "Downloads")
                    if bool(args.get("undo")):
                        self._set_status("Undoing folder organization...", folder, "#f59e0b")
                        result = await asyncio.to_thread(undo_last_organize, UNDO_ORG_PATH)
                    else:
                        dry = bool(args.get("dry_run", False))
                        self._set_status(f"Organizing {folder}...", "Sorting files into clean category folders", "#38bdf8")
                        result = await asyncio.to_thread(organize_folder, folder, undo_log_path=UNDO_ORG_PATH, dry_run=dry)
                        if result.get("ok") and not dry:
                            self._set_status(
                                f"Organized {folder} ({result.get('moved_count', 0)} files)",
                                "All files sorted safely (say 'undo' anytime)",
                                "#22c55e",
                            )
            elif name == "set_wake_word":
                ww = str(args.get("wake_word") or "").strip()
                self._apply_wake_word(ww)
                result = {"ok": True, "wake_word": ww, "mode": "wake_word" if ww else "always_listening"}
            elif name == "request_user_handoff":
                reason = str(args.get("reason") or "Please complete login and click Resume.")
                resumed = await self._ask_user_handoff(reason)
                result = {"resumed": resumed, "note": "User clicked Resume — check the newest frame and continue!" if resumed else "User cancelled."}
            elif name == "confirm":
                approved = await self._ask_confirmation(str(args.get("action") or "Sensitive action"))
                result = {"approved": approved}
            elif name == "set_overlay_style":
                tc = str(args.get("text_color") or "")
                bc = str(args.get("bg_color") or "")
                bdc = str(args.get("border_color") or "")
                fs = int(args.get("font_size") or 0)
                self._ui(lambda: self.overlay.set_style(tc, bc, bdc, fs))
                result = {"ok": True}
            elif name == "say":
                msg = str(args.get("text") or "")
                col = str(args.get("color") or "")
                bg = str(args.get("bg") or "")
                self._set_status(self.app_name, msg[:75], "#22c55e")
                self._ui(lambda m=msg, c=col, b=bg: self.overlay.draw_answer(m, text_color=c, bg_color=b))
                result = {"ok": True}
            elif name == "show_output":
                title = str(args.get("title") or "SkyPilot Output")
                content = str(args.get("content") or "")
                kind = str(args.get("kind") or "summary")
                self._set_status(f"Opened {kind}: {title[:34]}", "Dedicated copyable popup window open", "#22c55e")
                self._ui(lambda t=title, c=content, k=kind: open_output_popup(self.root, t, c, k))
                result = {"ok": True, "popup_opened": True, "chars": len(content)}
            elif name == "draw":
                result = await self._handle_draw(list(args.get("lines") or []))
            elif name == "draw_scene":
                title = str(args.get("title") or "")
                elements = list(args.get("elements") or [])
                self._set_status(f"Sketching: {title[:36]}", f"Animating {len(elements)} live strokes on overlay", "#38bdf8")
                self._ui(lambda t=title, els=elements: self.overlay.draw_scene(t, els))
                result = {"ok": True, "elements_drawn": len(elements)}
            else:
                result = {"error": f"unknown tool {name}"}
        except Exception as exc:
            _log(f"TOOL {name} EXCEPTION:\n{traceback.format_exc()}")
            result = {"error": str(exc)[:180]}
        if self._backend:
            await self._backend.send_tool_result(ev.call_id, name, result)

    async def _video_feeder(self, backend) -> None:
        last_seq = -1
        last_sent = 0.0
        while not self._shutdown.is_set() and not self._reconnect.is_set():
            if not self.perm_screen:
                await asyncio.sleep(0.5)
                continue
            frame = self._latest_frame()
            now = time.monotonic()
            active = (now - max(self._last_voice_t, self._last_tool_t)) < 6.0
            gap = 0.9 if active else 2.5
            if frame and (frame.seq != last_seq) and (now - last_sent >= gap):
                try:
                    await backend.send_frame(frame)
                    last_seq = frame.seq
                    last_sent = now
                except Exception:
                    await asyncio.sleep(0.5)
            await asyncio.sleep(0.18)

    async def _audio_feeder(self, backend) -> None:
        audio_q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=40)
        loop = asyncio.get_running_loop()

        def cb(indata, frames, time_info, status):
            if self.mic_on and self.perm_mic and not self._shutdown.is_set():
                try:
                    loop.call_soon_threadsafe(audio_q.put_nowait, bytes(indata))
                except Exception:
                    pass

        try:
            with sd.RawInputStream(samplerate=MIC_RATE, channels=1, dtype="int16", blocksize=MIC_BLOCK, callback=cb):
                while not self._shutdown.is_set() and not self._reconnect.is_set():
                    try:
                        chunk = await asyncio.wait_for(audio_q.get(), timeout=0.25)
                    except asyncio.TimeoutError:
                        continue
                    if voiced(chunk, threshold=0.012):
                        self._last_voice_t = time.monotonic()
                    try:
                        await backend.send_audio(chunk, MIC_RATE)
                    except Exception:
                        await asyncio.sleep(0.2)
        except Exception as exc:
            self._set_status("Mic error", str(exc)[:75], "#ef4444")

    def _call_custom_vision_api(self, user_text: str, frame: Frame | None) -> dict[str, Any]:
        """Run a Custom OpenAI-compatible or OpenRouter vision turn returning structured SkyPilot actions."""
        if self.active_provider == "openrouter":
            base_url = "https://openrouter.ai/api/v1"
            api_key = (self.settings.get("openrouter_api_key") or "").strip()
            model = (self.settings.get("openrouter_model") or "google/gemini-3.1-flash-lite").strip()
        else:
            base_url = (self.settings.get("custom_base_url") or "").strip().rstrip("/")
            api_key = (self.settings.get("custom_api_key") or "").strip()
            model = (self.settings.get("custom_model") or "").strip()

        endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
        sys_msg = (
            build_system_prompt(self.app_name, self.memory.summary_text(), self.wake_word)
            + '\n\nRespond ONLY with strict JSON: {"say": "short reply", "lines": ["act line 1", ...], '
            '"windows_feature": "", "switch_window": "", "organize_folder": "", "wake_word": "", '
            '"overlay_style": {"text_color": "", "bg_color": ""}, '
            '"draw_scene": {"title": "", "elements": []}, '
            '"popup": {"title": "", "content": "", "kind": "summary"}, '
            '"continue": false} '
            '(set "continue": true if more steps remain after these actions; omit empty optional fields).'
        )
        content: list[dict[str, Any]] = [{"type": "text", "text": user_text}]
        if frame and self.perm_screen:
            b64 = base64.b64encode(frame.jpeg).decode("ascii")
            content.insert(0, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})

        payload = json.dumps({
            "model": model,
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": content},
            ],
            "max_tokens": 900,
            "temperature": 0.2,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
        raw = ((body.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                pass
        return {"say": raw.strip()[:220]}

    async def _custom_voice_feeder(self) -> None:
        """Continuous hands-free microphone listener for Custom API and OpenRouter models."""
        block_frames = 800  # 50 ms at 16 kHz
        speech_rms = 340.0
        silence_stop_s = 0.95
        min_speech_s = 0.30
        max_utt_s = 16.0

        def _record_one() -> bytes | None:
            pre_roll: deque[bytes] = deque(maxlen=6)
            chunks: list[bytes] = []
            heard = False
            t_start = 0.0
            t_last = 0.0
            with sd.RawInputStream(samplerate=MIC_RATE, channels=1, dtype="int16", blocksize=block_frames) as stream:
                while not self._shutdown.is_set() and not self._reconnect.is_set():
                    if not self.mic_on or not self.perm_mic or self._custom_busy.is_set():
                        heard = False
                        chunks.clear()
                        pre_roll.clear()
                        time.sleep(0.1)
                        continue
                    data, _ovf = stream.read(block_frames)
                    raw = bytes(data)
                    rms = pcm_rms(raw)
                    now = time.monotonic()
                    if not heard:
                        pre_roll.append(raw)
                        if rms >= speech_rms:
                            heard = True
                            t_start = now
                            t_last = now
                            chunks.extend(pre_roll)
                            self._set_status("Hearing you...", "Keep speaking — auto-runs when you pause", "#f97316")
                    else:
                        chunks.append(raw)
                        if rms >= speech_rms:
                            t_last = now
                        if (now - t_last) >= silence_stop_s:
                            if (t_last - t_start) >= min_speech_s:
                                return b"".join(chunks)
                            heard = False
                            chunks.clear()
                            pre_roll.clear()
                            self._set_status(
                                f"{self.active_provider.title()} Voice Ready  •  Just speak",
                                f"Mic active ({select_stt_backend_label(self.settings)})  •  Ctrl+Space toggles Mic",
                                "#22c55e",
                            )
                        elif (now - t_start) >= max_utt_s:
                            return b"".join(chunks)
            return None

        while not self._shutdown.is_set() and not self._reconnect.is_set():
            try:
                pcm = await asyncio.to_thread(_record_one)
            except Exception as exc:
                self._set_status("Mic error (Custom mode)", str(exc)[:75], "#ef4444")
                await asyncio.sleep(2.0)
                continue
            if not pcm or self._shutdown.is_set() or self._reconnect.is_set():
                continue

            stt_name = select_stt_backend_label(self.settings)
            self._set_status("Transcribing speech...", f"Using {stt_name}", "#a855f7")
            try:
                transcript, used = await transcribe_pcm_smart(pcm, MIC_RATE, self.settings, self.cfg)
            except Exception as exc:
                _log(f"Custom STT error: {exc}")
                continue

            cleaned = re.sub(r"[^\w\s]", "", transcript or "").strip()
            if not cleaned or len(cleaned) < 2:
                self._set_status(
                    f"{self.active_provider.title()} Voice Ready  •  Just speak",
                    f"Mic active ({stt_name})  •  Ctrl+Space toggles Mic",
                    "#22c55e",
                )
                continue

            # Respect Wake-Word mode if enabled
            if self.wake_word and self.wake_word.lower() not in cleaned.lower():
                self._set_status(f'Wake-word active ("{self.wake_word}")', f'Ignored background talk: "{cleaned[:36]}"', "#a855f7")
                continue

            if cleaned.lower() in {"stop", "cancel", "stop it"}:
                self.emergency_stop()
                continue

            self._set_status(f'You: "{transcript[:42]}"', f"Heard via {used}", "#f97316")
            try:
                self._custom_cmd_q.put_nowait(transcript)
            except queue.Full:
                pass

    async def _run_custom_http_loop(self) -> None:
        """Continuous voice + vision + text loop when user selects OpenRouter or Custom API."""
        model_label = (
            self.settings.get("openrouter_model")
            if self.active_provider == "openrouter"
            else self.settings.get("custom_model")
        ) or self.active_provider
        stt_label = select_stt_backend_label(self.settings)
        self._set_status(
            f"{self.active_provider.title()} Voice Ready  •  Just speak",
            f"Model: {model_label}  •  Voice: {stt_label}  •  Ctrl+Space toggles Mic",
            "#22c55e",
        )
        voice_task = asyncio.create_task(self._custom_voice_feeder())
        try:
            while not self._shutdown.is_set() and not self._reconnect.is_set():
                try:
                    user_text = await asyncio.to_thread(self._custom_cmd_q.get, True, 0.25)
                except queue.Empty:
                    continue
                if not user_text:
                    continue
                self._custom_busy.set()
                try:
                    cur_prompt = user_text
                    for step_idx in range(1, 7):
                        if self._shutdown.is_set() or self._reconnect.is_set() or self._cancel_act.is_set():
                            break
                        self._set_status(f"Thinking ({model_label[:22]})...", cur_prompt[:60], "#38bdf8")
                        frame = self._latest_frame()
                        plan = await asyncio.to_thread(self._call_custom_vision_api, cur_prompt, frame)

                        if plan.get("wake_word") is not None and plan.get("wake_word") != "":
                            self._apply_wake_word(str(plan["wake_word"]))
                        ov_st = plan.get("overlay_style")
                        if isinstance(ov_st, dict) and (ov_st.get("text_color") or ov_st.get("bg_color")):
                            self._ui(lambda s=ov_st: self.overlay.set_style(str(s.get("text_color") or ""), str(s.get("bg_color") or "")))
                        if plan.get("windows_feature"):
                            await asyncio.to_thread(run_windows_feature, str(plan["windows_feature"]))
                        if plan.get("switch_window"):
                            q = str(plan["switch_window"])
                            wins = enum_visible_windows({self.app_name, "SkyPilot Overlay"})
                            matched = next(((h, t) for h, t in wins if q.lower() in t.lower()), None)
                            if matched:
                                focus_hwnd(matched[0])
                        if plan.get("organize_folder") and self.perm_files:
                            await asyncio.to_thread(organize_folder, str(plan["organize_folder"]), undo_log_path=UNDO_ORG_PATH)
                        if plan.get("lines"):
                            await self._handle_act(list(plan["lines"]))
                        ds = plan.get("draw_scene")
                        if isinstance(ds, dict) and ds.get("elements"):
                            self._ui(lambda d=ds: self.overlay.draw_scene(str(d.get("title") or ""), list(d["elements"])))
                        pop = plan.get("popup")
                        if isinstance(pop, dict) and pop.get("content"):
                            self._ui(lambda p=pop: open_output_popup(self.root, str(p.get("title") or "SkyPilot Output"), str(p["content"]), str(p.get("kind") or "summary")))
                        if plan.get("say"):
                            msg = str(plan["say"])
                            self._set_status(self.app_name, msg[:75], "#22c55e")
                            self._ui(lambda m=msg: self.overlay.draw_answer(m))
                            if self.speaker_on:
                                speak_windows_tts(msg)

                        if not plan.get("continue"):
                            break
                        await asyncio.sleep(0.45)
                        cur_prompt = f'Continue completing the original instruction: "{user_text}" (step {step_idx + 1}; check the updated screen and finish remaining steps).'
                except Exception as exc:
                    _log(f"Custom/OpenRouter error: {exc}")
                    self._set_status("Custom API error", str(exc)[:75], "#ef4444")
                finally:
                    self._cancel_act.clear()
                    await asyncio.sleep(0.6)  # brief tail pause so TTS doesn't re-trigger mic
                    self._custom_busy.clear()
                    if not self._shutdown.is_set() and not self._reconnect.is_set() and not self.wake_word:
                        self._set_status(
                            f"{self.active_provider.title()} Voice Ready  •  Just speak",
                            f"Model: {model_label}  •  Voice: {stt_label}  •  Ctrl+Space toggles Mic",
                            "#22c55e",
                        )
        finally:
            voice_task.cancel()

    async def _live_session_loop(self) -> None:
        while not self._shutdown.is_set():
            self._reconnect.clear()
            if self.active_provider in ("custom", "openrouter"):
                await self._run_custom_http_loop()
                continue
            try:
                self._set_status("Connecting realtime stream...", self.live_spec, "#eab308")
                backend = make_backend(self.live_spec, self.cfg)
                prompt = build_system_prompt(self.app_name, self.memory.summary_text(), self.wake_word)
                await backend.connect(prompt, SKYPILOT_TOOLS)
                _log(f"Connected {self.app_name} -> {self.live_spec}, grounder={self.grounder_spec}")
                self._backend = backend
                self._set_status("Watching & Listening...", f"Ready  •  {self.live_spec}  •  Ctrl+Space toggles Mic", "#22c55e")

                vid_task = asyncio.create_task(self._video_feeder(backend))
                aud_task = asyncio.create_task(self._audio_feeder(backend))
                out_buf = ""
                try:
                    async for ev in backend.events():
                        if self._shutdown.is_set() or self._reconnect.is_set():
                            break
                        if ev.kind == "audio_out" and ev.audio and self.speaker_on:
                            try:
                                self._audio_out_q.put_nowait(ev.audio)
                            except queue.Full:
                                pass
                        elif ev.kind == "transcript_in" and ev.text:
                            self._last_voice_t = time.monotonic()
                            self._set_status(f'You: "{ev.text.strip()[:42]}"', color="#f97316")
                        elif ev.kind == "transcript_out" and ev.text:
                            out_buf = (out_buf + ev.text)[-80:]
                            self._set_status(out_buf.strip()[:44], out_buf.strip(), "#22c55e")
                        elif ev.kind == "turn_complete":
                            out_buf = ""
                            if self.mic_on and not self.wake_word:
                                self._set_status("Watching & Listening...", color="#22c55e")
                        elif ev.kind == "interrupted":
                            out_buf = ""
                            while not self._audio_out_q.empty():
                                try:
                                    self._audio_out_q.get_nowait()
                                except queue.Empty:
                                    break
                        elif ev.kind == "tool_call":
                            asyncio.create_task(self._handle_tool(ev))
                finally:
                    vid_task.cancel()
                    aud_task.cancel()
                    await backend.close()
                    self._backend = None
            except Exception as exc:
                if self._reconnect.is_set():
                    continue
                _log(f"Session error: {exc}")
                self._set_status("Reconnecting...", str(exc)[:75], "#ef4444")
                await asyncio.sleep(2.5)

    def quit_app(self) -> None:
        self._shutdown.set()
        self._cancel_act.set()
        self._resolve_confirm(False)
        self._resolve_handoff(False)
        try:
            self.capturer.stop()
        except Exception:
            pass
        try:
            self.executor.release_all()
        except Exception:
            pass
        if self._hotkey_tid:
            ctypes.windll.user32.PostThreadMessageW(self._hotkey_tid, 0x0012, 0, 0)
        try:
            self.overlay.win.destroy()
        except Exception:
            pass
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    settings = load_settings()
    if not has_valid_key(settings) or not settings.get("permissions_granted"):
        # First-run Access Consent + API Setup Wizard for downloaded desktop users
        saved = open_settings_dialog(None, first_run=True)
        if not saved:
            return
        settings = saved
    app = SkyPilotApp(settings)
    app.run()


if __name__ == "__main__":
    main()
