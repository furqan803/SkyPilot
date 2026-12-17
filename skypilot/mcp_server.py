"""SkyPilot MCP Server — integrates realtime voice, live screen monitoring,
autonomous Windows OS navigation, multi-task memory, and dedicated copyable
summary/script popups directly into Antigravity.
"""

from __future__ import annotations

import asyncio
import ctypes
from io import BytesIO
import os
import re
import subprocess
import sys
import tempfile
import time
from typing import Any

from mcp.server.fastmcp import FastMCP
from PIL import Image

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
from freefall.capture.displays import list_displays
from freefall.clock import SessionClock
from freefall.commands import Rejected, parse_line
from freefall.config import load_config
from freefall.live.agent import REF, REF_VERBS, _VERB
from freefall.live.resolve import ProviderGrounder, Resolver
from freefall.types import Frame

from .memory import TaskMemory
from .organizer import organize_folder, undo_last_organize
from .safety import detect_hard_blocked_action, detect_sensitive_action, frame_to_screen, normalize_command_line
from .win_knowledge import run_windows_feature
from .windows_control import WIN_APP_ALIASES, enum_visible_windows, focus_hwnd, get_cursor_pos

DATA_DIR = os.environ.get("SKYPILOT_DATA_DIR") or os.path.join(os.path.expanduser("~"), ".config", "freefall")
TASKS_PATH = os.path.join(DATA_DIR, "tasks.json")
UNDO_ORG_PATH = os.path.join(DATA_DIR, "last_organize_undo.json")
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

mcp = FastMCP("skypilot-realtime")


def _load_env_from_ps1() -> None:
    """Hydrate GEMINI_API_KEY / custom model env vars from model-config.ps1 if not already in env."""
    candidates = [
        os.path.join(REPO_DIR, "model-config.ps1"),
        os.path.join(DATA_DIR, "model-config.ps1"),
    ]
    for path in candidates:
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
            for var, env_name in (
                ("GEMINI_API_KEY", "GEMINI_API_KEY"),
                ("OPENAI_API_KEY", "OPENAI_API_KEY"),
                ("CUSTOM_BASE_URL", "FREEFALL_OPENAI_COMPATIBLE_BASE_URL"),
                ("CUSTOM_API_KEY", "OPENAI_COMPATIBLE_API_KEY"),
                ("LIVE_MODEL", "FREEFALL_HUD_LIVE"),
                ("GROUNDER_MODEL", "FREEFALL_HUD_GROUNDER"),
                ("APP_NAME", "SKYPILOT_NAME"),
            ):
                if os.environ.get(env_name):
                    continue
                m = re.search(rf'^\${var}\s*=\s*"([^"]*)"', text, re.MULTILINE)
                if m and m.group(1) and not m.group(1).startswith("YOUR_"):
                    os.environ[env_name] = m.group(1)
            break
        except Exception:
            pass


def _send_inputs(inputs: list[INPUT]) -> None:
    if not inputs:
        return
    arr = (INPUT * len(inputs))(*inputs)
    ctypes.windll.user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _grab_frame(max_edge: int = 1280) -> tuple[Frame, Image.Image, Any]:
    displays = list_displays()
    display = next((d for d in displays if d.is_main), displays[0])
    img = MSSBackend().grab(display, max_edge)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=78)
    frame = Frame(jpeg=buf.getvalue(), width=img.width, height=img.height, t=time.monotonic(), seq=1, display=display)
    return frame, img, display


def _smooth_move(tx: int, ty: int, steps: int = 12, dt: float = 0.01) -> None:
    sx, sy = get_cursor_pos()
    user32 = ctypes.windll.user32
    for i in range(1, steps + 1):
        t = i / steps
        eased = 1.0 - (1.0 - t) * (1.0 - t)
        user32.SetCursorPos(int(round(sx + (tx - sx) * eased)), int(round(sy + (ty - sy) * eased)))
        time.sleep(dt)


def _foreground_title() -> str:
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value.strip()


@mcp.tool()
def skypilot_launch_realtime_hud(speed: str = "normal", safe_confirm: bool = True) -> dict[str, Any]:
    """Launch the Skydive-style SkyPilot floating realtime voice + live-video HUD on Windows.

    Args:
        speed: Visible cursor & realtime typing speed ("fast", "normal", or "slow").
        safe_confirm: Ask confirmation on the HUD before sensitive actions (default True).
    """
    _load_env_from_ps1()
    env = os.environ.copy()
    env["SKYPILOT_SPEED"] = speed if speed in ("fast", "normal", "slow") else "normal"
    env["SKYPILOT_CONFIRM"] = "1" if safe_confirm else "0"
    env.setdefault("SKYPILOT_NAME", "SkyPilot")
    env.setdefault("FREEFALL_HUD_LIVE", "gemini-live:gemini-4-live")
    env.setdefault("FREEFALL_HUD_GROUNDER", "gemini:gemini-3.1-flash-lite")

    pylibs = [os.path.join(REPO_DIR, "pylibs"), os.path.join(DATA_DIR, "pylibs")]
    py_paths = [REPO_DIR] + [p for p in pylibs if os.path.exists(p)]
    if env.get("PYTHONPATH"):
        py_paths.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = ";".join(py_paths)

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    proc = subprocess.Popen(
        [sys.executable, "-B", "-m", "skypilot"],
        env=env,
        cwd=REPO_DIR,
        creationflags=creationflags,
    )
    return {
        "launched": True,
        "pid": proc.pid,
        "live_model": env["FREEFALL_HUD_LIVE"],
        "grounder": env["FREEFALL_HUD_GROUNDER"],
        "speed": env["SKYPILOT_SPEED"],
        "note": "SkyPilot realtime voice + live video floating HUD is now open on your screen (Ctrl+Space toggles Mic).",
    }


@mcp.tool()
def skypilot_capture_screen(max_edge: int = 1280) -> dict[str, Any]:
    """Capture a live screenshot of the Windows desktop for screen monitoring.

    Returns the saved PNG path (viewable with read_file), dimensions, active window title,
    and currently open desktop windows.
    """
    frame, img, display = _grab_frame(max_edge=max_edge)
    out_dir = os.path.join(tempfile.gettempdir(), "skypilot_screens")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"screen_{int(time.time() * 1000)}.png")
    img.save(path, format="PNG")
    wins = [title for _h, title in enum_visible_windows({"SkyPilot", "SkyPilot Overlay"})[:15]]
    return {
        "path": path,
        "frame_width": frame.width,
        "frame_height": frame.height,
        "display_width": int(display.width_pt),
        "display_height": int(display.height_pt),
        "active_window": _foreground_title(),
        "open_windows": wins,
    }


@mcp.tool()
async def skypilot_navigate_os(lines: list[str], confirm_sensitive: bool = False) -> dict[str, Any]:
    """Autonomously navigate Windows OS with visible smooth cursor movement, realtime typing, scrolling, dragging, and app opening.

    Supported command lines:
      - open "Chrome" | open "https://youtube.com"  (focuses existing window first if open)
      - click @"Search bar" | click 640 360 | double @"icon" | right @"item"
      - drag 350 400 650 520 | drag @"from" @"to"
      - scroll down 6 | scroll up 6 | scroll @"main area" 0 -6
      - type "hello world"
      - press enter | press ctrl+l | press win
      - wait 300

    Args:
        lines: Ordered list of SkyPilot command lines.
        confirm_sensitive: Must be True to allow sensitive actions (pay, delete, send, login, alt+f4).
    """
    _load_env_from_ps1()
    cfg = load_config()
    clock = SessionClock()
    executor = Executor(WindowsBackend(), clock, live=True)
    grounder_spec = os.environ.get("FREEFALL_HUD_GROUNDER", "gemini:gemini-3.1-flash-lite")
    frame, _img, display = _grab_frame()
    grounder = ProviderGrounder(grounder_spec, cfg) if grounder_spec else None
    resolver = Resolver(None, grounder, lambda: frame)

    results: list[str] = []
    sw, sh = int(display.width_pt), int(display.height_pt)

    for raw in lines:
        hard_err = detect_hard_blocked_action(raw)
        if hard_err:
            results.append(f"{raw} (blocked: {hard_err})")
            return {"ok": False, "hard_blocked": True, "reason": hard_err, "results": results}

        sens = detect_sensitive_action(raw)
        if sens and not confirm_sensitive:
            results.append(f"{raw} (blocked: sensitive action '{sens}' requires explicit user confirmation)")
            return {"ok": False, "needs_confirmation": True, "sensitive_action": sens, "results": results}

        norm = normalize_command_line(raw, frame.width, frame.height)
        m_verb = _VERB.match(norm)
        verb_pre = m_verb.group(1).lower() if m_verb else ""
        resolved = norm
        if "@" in norm and verb_pre in (REF_VERBS | {"right"}):
            for match in list(REF.finditer(norm)):
                target = (match.group(1) or match.group(2) or "").strip()
                found = await resolver.find(target)
                if not found:
                    results.append(f"{raw} (error: could not locate {match.group(0)})")
                    return {"ok": False, "results": results}
                resolved = resolved.replace(match.group(0), f"{found.x} {found.y}", 1)

        if resolved.lower().startswith("right "):
            parts = resolved.split()
            if len(parts) == 3:
                resolved = f"click {parts[1]} {parts[2]} right"

        parsed = parse_line(resolved)
        if parsed is None or isinstance(parsed, Rejected):
            reason = parsed.reason if isinstance(parsed, Rejected) else "unrecognized syntax"
            results.append(f"{raw} (rejected: {reason})")
            return {"ok": False, "results": results}

        verb = parsed.verb
        if verb == "open":
            target = str(parsed.args.get("text") or "").strip()
            if target.startswith(("http://", "https://", "ms-settings:")):
                os.startfile(target)  # type: ignore[attr-defined]
                results.append(f"{resolved} (ok: opened url)")
            else:
                wins = enum_visible_windows({"SkyPilot", "SkyPilot Overlay"})
                matched = next(((h, t) for h, t in wins if target.lower() in t.lower()), None)
                if matched:
                    focus_hwnd(matched[0])
                    results.append(f"{resolved} (ok: focused {matched[1]})")
                else:
                    launch = WIN_APP_ALIASES.get(target.lower(), target)
                    subprocess.run(
                        ["cmd", "/c", "start", "", launch],
                        capture_output=True,
                        timeout=3,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    results.append(f"{resolved} (ok: launched {launch})")
            await asyncio.sleep(0.35)
        elif verb == "type":
            for ch in str(parsed.args.get("text") or ""):
                units = ch.encode("utf-16-le")
                inputs = []
                for i in range(0, len(units), 2):
                    cu = units[i] | (units[i + 1] << 8)
                    inputs.append(_key_input(scan=cu, flags=KEYEVENTF_UNICODE))
                    inputs.append(_key_input(scan=cu, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
                _send_inputs(inputs)
                await asyncio.sleep(0.015)
            results.append(f"{resolved} (ok)")
        elif verb == "scroll":
            sx, sy = frame_to_screen(int(parsed.args["x"]), int(parsed.args["y"]), frame.width, frame.height, sw, sh)
            await asyncio.to_thread(_smooth_move, sx, sy)
            dy = int(parsed.args.get("dy", 0))
            dx = int(parsed.args.get("dx", 0))
            if dy:
                step = WHEEL_DELTA if dy > 0 else -WHEEL_DELTA
                for _ in range(min(24, max(1, abs(dy)))):
                    _send_inputs([_mouse_input(MOUSEEVENTF_WHEEL, data=step)])
                    await asyncio.sleep(0.015)
            if dx:
                step = -WHEEL_DELTA if dx > 0 else WHEEL_DELTA
                for _ in range(min(20, max(1, abs(dx)))):
                    _send_inputs([_mouse_input(MOUSEEVENTF_HWHEEL, data=step)])
                    await asyncio.sleep(0.015)
            results.append(f"{resolved} (ok)")
        elif verb == "drag":
            x1, y1 = frame_to_screen(int(parsed.args["x1"]), int(parsed.args["y1"]), frame.width, frame.height, sw, sh)
            x2, y2 = frame_to_screen(int(parsed.args["x2"]), int(parsed.args["y2"]), frame.width, frame.height, sw, sh)
            await asyncio.to_thread(_smooth_move, x1, y1)
            _send_inputs([_mouse_input(MOUSEEVENTF_LEFTDOWN)])
            await asyncio.sleep(0.03)
            await asyncio.to_thread(_smooth_move, x2, y2, 16, 0.012)
            _send_inputs([_mouse_input(MOUSEEVENTF_LEFTUP)])
            results.append(f"{resolved} (ok)")
        elif verb in ("click", "double", "move"):
            sx, sy = frame_to_screen(int(parsed.args["x"]), int(parsed.args["y"]), frame.width, frame.height, sw, sh)
            await asyncio.to_thread(_smooth_move, sx, sy)
            if verb in ("click", "double"):
                res = await executor.execute(parsed, frame)
                if res.error:
                    results.append(f"{resolved} (error: {res.error})")
                    return {"ok": False, "results": results}
            results.append(f"{resolved} (ok)")
        else:
            res = await executor.execute(parsed, frame)
            if res.error:
                results.append(f"{resolved} (error: {res.error})")
                return {"ok": False, "results": results}
            results.append(f"{resolved} (ok)")

        frame, _img, display = _grab_frame()

    return {"ok": True, "results": results}


@mcp.tool()
def skypilot_windows(action: str = "list", query: str = "") -> dict[str, Any]:
    """List open Windows apps or switch instantly to an existing window by title/app substring."""
    wins = enum_visible_windows({"SkyPilot", "SkyPilot Overlay"})
    if action == "switch" and query:
        matched = next(((h, t) for h, t in wins if query.lower() in t.lower()), None)
        if matched:
            focus_hwnd(matched[0])
            mem = TaskMemory(TASKS_PATH)
            saved = mem.switch_to(query)
            return {"switched": True, "window": matched[1], "saved_task": saved}
        return {"switched": False, "open_windows": [t for _h, t in wins[:20]]}
    return {"active_window": _foreground_title(), "open_windows": [t for _h, t in wins[:25]]}


@mcp.tool()
def skypilot_tasks(
    op: str = "list",
    app: str = "",
    title: str = "",
    step: str = "",
    status: str = "",
) -> dict[str, Any]:
    """Read or update SkyPilot's persistent multi-task memory across Windows apps."""
    mem = TaskMemory(TASKS_PATH)
    if op == "start":
        return {"ok": True, "task": mem.start(app, title, step)}
    if op == "update":
        return {"ok": True, "task": mem.update(app, step=step, status=status, title=title)}
    if op == "switch":
        return {"ok": True, "task": mem.switch_to(app), "active_tasks": mem.active_list()}
    if op == "done":
        return {"ok": True, "task": mem.mark_done(app)}
    if op == "clear":
        mem.clear_all()
        return {"ok": True}
    return {"active_tasks": mem.active_list()}


@mcp.tool()
def skypilot_windows_feature(feature: str, value: str = "") -> dict[str, Any]:
    """Instantly trigger any Windows 10/11 OS Settings page or system action (<50ms):
    wifi, bluetooth, display, dark mode, sound, battery, storage, apps, startup, update, privacy,
    snap_left, snap_right, maximize, minimize, task_manager, snip, clipboard_history, volume_up, volume_down, volume_mute, open_downloads."""
    return run_windows_feature(feature, value)


@mcp.tool()
def skypilot_organize_folder(folder: str = "Downloads", undo: bool = False, dry_run: bool = False) -> dict[str, Any]:
    """Safely organize loose files in a folder (Downloads, Desktop, Documents, or path) into tidy category subfolders with full Undo support."""
    if undo:
        return undo_last_organize(UNDO_ORG_PATH)
    return organize_folder(folder, undo_log_path=UNDO_ORG_PATH, dry_run=dry_run)


@mcp.tool()
def skypilot_show_popup(title: str, content: str, kind: str = "summary") -> dict[str, Any]:
    """Open a dedicated copyable dark-glass popup window on the user's screen.

    Use this whenever the user asks for a summary, script, code snippet, outline, or draft
    so they can easily view, copy with one click, or save the full text.

    Args:
        title: Header title for the popup window.
        content: The full summary, script, or code text.
        kind: One of "summary", "script", "code", or "notes".
    """
    safe_kind = kind if kind in ("summary", "script", "code", "notes") else "summary"
    fd, tmp_path = tempfile.mkstemp(prefix="skypilot_popup_", suffix=".txt")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(content)

    env = os.environ.copy()
    py_paths = [REPO_DIR]
    if env.get("PYTHONPATH"):
        py_paths.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = ";".join(py_paths)

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    proc = subprocess.Popen(
        [sys.executable, "-B", "-m", "skypilot.popup", "--title", title, "--kind", safe_kind, "--file", tmp_path, "--cleanup"],
        env=env,
        cwd=REPO_DIR,
        creationflags=creationflags,
    )
    return {"opened": True, "pid": proc.pid, "title": title, "kind": safe_kind, "chars": len(content)}


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
