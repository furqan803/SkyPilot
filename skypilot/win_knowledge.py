"""Windows 10/11 OS Mastery Engine — instant Settings URIs, window snapping,
system controls, media/volume keys, virtual desktops, and OS prompt expertise.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import time
from typing import Any

# Direct Windows 10/11 `ms-settings:` deep links (opens exact Settings page in <50ms)
WINDOWS_SETTINGS_URIS: dict[str, str] = {
    "settings":           "ms-settings:",
    "wifi":               "ms-settings:network-wifi",
    "wi-fi":              "ms-settings:network-wifi",
    "network":            "ms-settings:network-status",
    "ethernet":           "ms-settings:network-ethernet",
    "vpn":                "ms-settings:network-vpn",
    "airplane":           "ms-settings:network-airplanemode",
    "hotspot":            "ms-settings:network-mobilehotspot",
    "proxy":              "ms-settings:network-proxy",
    "bluetooth":          "ms-settings:bluetooth",
    "devices":            "ms-settings:connecteddevices",
    "printers":           "ms-settings:printers",
    "display":            "ms-settings:display",
    "screen":             "ms-settings:display",
    "resolution":         "ms-settings:display",
    "nightlight":         "ms-settings:nightlight",
    "night light":        "ms-settings:nightlight",
    "dark mode":          "ms-settings:personalization-colors",
    "colors":             "ms-settings:personalization-colors",
    "theme":              "ms-settings:themes",
    "wallpaper":          "ms-settings:personalization-background",
    "background":         "ms-settings:personalization-background",
    "lockscreen":         "ms-settings:lockscreen",
    "taskbar":            "ms-settings:taskbar",
    "start menu":         "ms-settings:personalization-start",
    "sound":              "ms-settings:sound",
    "audio":              "ms-settings:sound",
    "volume":             "ms-settings:apps-volume",
    "microphone":         "ms-settings:privacy-microphone",
    "mic permissions":    "ms-settings:privacy-microphone",
    "camera":             "ms-settings:privacy-webcam",
    "notifications":      "ms-settings:notifications",
    "focus":              "ms-settings:quiethours",
    "power":              "ms-settings:powersleep",
    "sleep":              "ms-settings:powersleep",
    "battery":            "ms-settings:batterysaver",
    "storage":            "ms-settings:storagesense",
    "cleanup":            "ms-settings:storagesense",
    "apps":               "ms-settings:appsfeatures",
    "installed apps":     "ms-settings:appsfeatures",
    "uninstall":          "ms-settings:appsfeatures",
    "default apps":       "ms-settings:defaultapps",
    "startup":            "ms-settings:startupapps",
    "startup apps":       "ms-settings:startupapps",
    "clipboard":          "ms-settings:clipboard",
    "multitasking":       "ms-settings:multitasking",
    "about":              "ms-settings:about",
    "system info":        "ms-settings:about",
    "update":             "ms-settings:windowsupdate",
    "windows update":     "ms-settings:windowsupdate",
    "defender":           "ms-settings:windowsdefender",
    "security":           "ms-settings:windowsdefender",
    "privacy":            "ms-settings:privacy",
    "accounts":           "ms-settings:yourinfo",
    "time":               "ms-settings:dateandtime",
    "date":               "ms-settings:dateandtime",
    "language":           "ms-settings:regionlanguage",
    "keyboard":           "ms-settings:typing",
    "mouse":              "ms-settings:mousetouchpad",
    "touchpad":           "ms-settings:devices-touchpad",
    "accessibility":      "ms-settings:easeofaccess-display",
    "recovery":           "ms-settings:recovery",
    "gaming":             "ms-settings:gaming-gamemode",
}

# Win32 virtual keys for instant media/volume/hotkey execution
_VK = {
    "win": 0x5B,
    "ctrl": 0xA2,
    "shift": 0xA0,
    "alt": 0xA4,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "tab": 0x09,
    "esc": 0x1B,
    "d": 0x44,
    "e": 0x45,
    "i": 0x49,
    "a": 0x41,
    "n": 0x4E,
    "r": 0x52,
    "s": 0x53,
    "v": 0x56,
    "period": 0xBE,
    "vol_mute": 0xAD,
    "vol_down": 0xAE,
    "vol_up": 0xAF,
    "media_next": 0xB0,
    "media_prev": 0xB1,
    "media_play": 0xB3,
}

KEYEVENTF_KEYUP = 0x0002
SW_MAXIMIZE = 3
SW_MINIMIZE = 6
SW_RESTORE = 9


def _tap_combo(*keys: str) -> None:
    user32 = ctypes.windll.user32
    vks = [_VK[k] for k in keys if k in _VK]
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.03)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def run_windows_feature(feature: str, value: str = "") -> dict[str, Any]:
    """Instantly execute a built-in Windows 10/11 OS feature, Settings page, or window management action.

    Examples:
      - Settings pages: "wifi", "bluetooth", "display", "dark mode", "sound", "storage",
        "apps", "startup", "update", "battery", "privacy", "about", "printers"
      - Window management: "maximize", "minimize", "restore", "snap_left", "snap_right",
        "show_desktop", "task_view", "new_desktop", "next_desktop", "prev_desktop"
      - Quick tools: "task_manager", "snip", "clipboard_history", "emoji", "quick_settings",
        "notifications_center", "explorer", "open_downloads", "open_desktop", "open_documents"
      - Media & volume: "volume_up", "volume_down", "volume_mute", "play_pause", "next_track", "prev_track"
    """
    raw = (feature or "").strip().lower()
    key = raw.replace("-", " ").replace("_", " ").strip()
    norm = raw.replace(" ", "_").replace("-", "_")

    # 1. Direct Windows Settings page lookup
    if key in WINDOWS_SETTINGS_URIS:
        uri = WINDOWS_SETTINGS_URIS[key]
        os.startfile(uri)  # type: ignore[attr-defined]
        return {"ok": True, "action": f"opened Windows Settings: {uri}"}
    for k, uri in WINDOWS_SETTINGS_URIS.items():
        if k in key and len(k) >= 4:
            os.startfile(uri)  # type: ignore[attr-defined]
            return {"ok": True, "action": f"opened Windows Settings: {uri}"}

    user32 = ctypes.windll.user32
    fg = user32.GetForegroundWindow()

    # 2. Instant Window Management
    if norm in ("maximize", "maximize_window", "fullscreen"):
        if fg:
            user32.ShowWindow(fg, SW_MAXIMIZE)
        return {"ok": True, "action": "maximized active window"}
    if norm in ("minimize", "minimize_window"):
        if fg:
            user32.ShowWindow(fg, SW_MINIMIZE)
        return {"ok": True, "action": "minimized active window"}
    if norm in ("restore", "restore_window", "unmaximize"):
        if fg:
            user32.ShowWindow(fg, SW_RESTORE)
        return {"ok": True, "action": "restored active window"}
    if norm in ("snap_left", "window_left"):
        _tap_combo("win", "left")
        return {"ok": True, "action": "snapped active window left"}
    if norm in ("snap_right", "window_right"):
        _tap_combo("win", "right")
        return {"ok": True, "action": "snapped active window right"}
    if norm in ("show_desktop", "minimize_all", "desktop"):
        _tap_combo("win", "d")
        return {"ok": True, "action": "toggled desktop"}
    if norm in ("task_view", "all_windows"):
        _tap_combo("win", "tab")
        return {"ok": True, "action": "opened Task View"}
    if norm == "new_desktop":
        _tap_combo("win", "ctrl", "d")
        return {"ok": True, "action": "created new virtual desktop"}
    if norm == "next_desktop":
        _tap_combo("win", "ctrl", "right")
        return {"ok": True, "action": "switched to next virtual desktop"}
    if norm == "prev_desktop":
        _tap_combo("win", "ctrl", "left")
        return {"ok": True, "action": "switched to previous virtual desktop"}

    # 3. Quick Windows Tools & Folders
    if norm in ("task_manager", "taskmgr"):
        subprocess.Popen(["taskmgr.exe"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return {"ok": True, "action": "opened Task Manager"}
    if norm in ("snip", "screenshot", "snipping_tool"):
        _tap_combo("win", "shift", "s")
        return {"ok": True, "action": "opened Windows Snipping Tool"}
    if norm in ("clipboard_history", "clipboard"):
        _tap_combo("win", "v")
        return {"ok": True, "action": "opened Clipboard History"}
    if norm in ("emoji", "emoji_picker"):
        _tap_combo("win", "period")
        return {"ok": True, "action": "opened Emoji Picker"}
    if norm in ("quick_settings", "action_center"):
        _tap_combo("win", "a")
        return {"ok": True, "action": "opened Quick Settings"}
    if norm in ("notifications_center", "notification_center"):
        _tap_combo("win", "n")
        return {"ok": True, "action": "opened Notification Center"}
    if norm in ("explorer", "file_explorer"):
        os.startfile(os.path.expanduser("~"))  # type: ignore[attr-defined]
        return {"ok": True, "action": "opened File Explorer"}
    if norm == "open_downloads":
        os.startfile(os.path.join(os.path.expanduser("~"), "Downloads"))  # type: ignore[attr-defined]
        return {"ok": True, "action": "opened Downloads folder"}
    if norm == "open_desktop":
        os.startfile(os.path.join(os.path.expanduser("~"), "Desktop"))  # type: ignore[attr-defined]
        return {"ok": True, "action": "opened Desktop folder"}
    if norm == "open_documents":
        os.startfile(os.path.join(os.path.expanduser("~"), "Documents"))  # type: ignore[attr-defined]
        return {"ok": True, "action": "opened Documents folder"}

    # 4. Volume & Media Controls
    steps = max(1, min(15, int(value))) if (value and value.isdigit()) else 4
    if norm in ("volume_up", "louder", "increase_volume"):
        for _ in range(steps):
            _tap_combo("vol_up")
            time.sleep(0.03)
        return {"ok": True, "action": f"increased volume ({steps} steps)"}
    if norm in ("volume_down", "quieter", "decrease_volume"):
        for _ in range(steps):
            _tap_combo("vol_down")
            time.sleep(0.03)
        return {"ok": True, "action": f"decreased volume ({steps} steps)"}
    if norm in ("volume_mute", "mute", "unmute"):
        _tap_combo("vol_mute")
        return {"ok": True, "action": "toggled mute"}
    if norm in ("play_pause", "play", "pause_media"):
        _tap_combo("media_play")
        return {"ok": True, "action": "toggled media play/pause"}
    if norm in ("next_track", "next_song"):
        _tap_combo("media_next")
        return {"ok": True, "action": "skipped to next track"}
    if norm in ("prev_track", "previous_track", "prev_song"):
        _tap_combo("media_prev")
        return {"ok": True, "action": "went to previous track"}

    return {
        "ok": False,
        "error": f"Unknown Windows feature '{feature}'. Known settings include: wifi, bluetooth, display, dark mode, sound, battery, storage, apps, startup, update, privacy, about; actions include: snap_left, snap_right, maximize, minimize, task_manager, snip, clipboard_history, volume_up, volume_down, volume_mute, open_downloads.",
    }


WINDOWS_OS_MASTERY_GUIDE = """WINDOWS 10/11 OS MASTERY (ALWAYS USE THE FASTEST PATH):
- NEVER waste turns clicking through Start -> Settings -> Submenus! Call `windows_feature(feature="...")` directly:
  * Settings: wifi, bluetooth, vpn, display, night light, dark mode, wallpaper, taskbar, sound, microphone, camera, battery, power, storage, apps, default apps, startup, update, defender, privacy, time, language, keyboard, mouse, printers, about.
  * Window layout: snap_left, snap_right, maximize, minimize, restore, show_desktop, task_view, new_desktop, next_desktop, prev_desktop.
  * System tools: task_manager, snip, clipboard_history, emoji, quick_settings, notifications_center, open_downloads, open_desktop, open_documents, explorer.
  * Media/Audio: volume_up, volume_down, volume_mute, play_pause, next_track, prev_track.
- KEYBOARD SHORTCUTS (instant, zero visual search needed):
  * Browsers (Chrome/Edge): `ctrl+l` (focus address bar immediately!), `ctrl+t` (new tab), `ctrl+w` (close tab), `ctrl+shift+t` (reopen closed tab), `ctrl+tab` (next tab), `ctrl+f` (find on page), `f5` (refresh), `alt+left` (back), `space` / `k` (YouTube play/pause), `f` (YouTube fullscreen).
  * File Explorer: `ctrl+l` (path bar), `ctrl+f` (search), `ctrl+shift+n` (new folder), `f2` (rename), `alt+up` (parent folder).
  * Text/Office/PowerPoint/CapCut: `ctrl+c` / `ctrl+v` / `ctrl+x` / `ctrl+z` (undo) / `ctrl+s` (save) / `ctrl+a` (select all).
  * PowerPoint: `ctrl+m` (new slide), `f5` (start slideshow).
  * CapCut: `space` (play/pause timeline), `ctrl+b` (split clip), `ctrl+z` (undo).
"""
