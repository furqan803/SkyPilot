"""Win32 window enumeration, foreground focusing, and smooth input helpers."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

SW_RESTORE = 9
SW_SHOW = 5

WIN_APP_ALIASES: dict[str, str] = {
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "firefox": "firefox",
    "notepad": "notepad",
    "calculator": "calc",
    "calc": "calc",
    "explorer": "explorer",
    "file explorer": "explorer",
    "cmd": "cmd",
    "command prompt": "cmd",
    "powershell": "powershell",
    "terminal": "wt",
    "windows terminal": "wt",
    "paint": "mspaint",
    "ms paint": "mspaint",
    "settings": "ms-settings:",
    "task manager": "taskmgr",
    "vs code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "spotify": "spotify",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "capcut": "capcut",
}

SPEED_PROFILES: dict[str, dict[str, float | int]] = {
    "fast":   {"move_steps": 6,  "move_dt": 0.008, "type_dt": 0.008},
    "normal": {"move_steps": 14, "move_dt": 0.011, "type_dt": 0.020},
    "slow":   {"move_steps": 24, "move_dt": 0.015, "type_dt": 0.040},
}


class _POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


def get_cursor_pos() -> tuple[int, int]:
    pt = _POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return int(pt.x), int(pt.y)


def enum_visible_windows(exclude_titles: set[str] | None = None) -> list[tuple[int, str]]:
    """Return a list of (hwnd, title) for visible top-level desktop windows."""
    excluded = (exclude_titles or set()) | {"Program Manager", "Settings", "Windows Input Experience"}
    user32 = ctypes.windll.user32
    results: list[tuple[int, str]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if not title or title in excluded:
            return True
        results.append((int(hwnd), title))
        return True

    user32.EnumWindows(callback, 0)
    return results


def focus_hwnd(hwnd: int) -> bool:
    """Restore and bring a Windows HWND reliably to the foreground."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        else:
            user32.ShowWindow(hwnd, SW_SHOW)
        fg = user32.GetForegroundWindow()
        cur_tid = kernel32.GetCurrentThreadId()
        fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        tgt_tid = user32.GetWindowThreadProcessId(hwnd, None)
        if fg_tid and fg_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, fg_tid, True)
        if tgt_tid and tgt_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, tgt_tid, True)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        if fg_tid and fg_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, fg_tid, False)
        if tgt_tid and tgt_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, tgt_tid, False)
        return True
    except Exception:
        return False
