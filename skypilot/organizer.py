"""Fast, safe local folder organizer (Downloads, Desktop, Documents, etc.) with full Undo support.

Never deletes any file — only moves top-level loose files into clean category subfolders
and records every move in an undo log so the user can reverse the entire operation anytime.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from typing import Any

CATEGORIES: dict[str, set[str]] = {
    "Images":     {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".ico", ".tiff", ".heic"},
    "Videos":     {".mp4", ".mov", ".mkv", ".avi", ".webm", ".wmv", ".flv", ".m4v"},
    "Audio":      {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma"},
    "Documents":  {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".csv", ".rtf", ".odt"},
    "Archives":   {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"},
    "Installers": {".exe", ".msi", ".msix", ".bat", ".cmd", ".ps1", ".apk", ".dmg", ".iso"},
    "Code":       {".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".json", ".yaml", ".yml", ".xml", ".sql", ".sh", ".cpp", ".c", ".java", ".go", ".rs"},
}

SHORTCUT_FOLDERS = {
    "downloads": lambda: os.path.join(os.path.expanduser("~"), "Downloads"),
    "desktop":   lambda: os.path.join(os.path.expanduser("~"), "Desktop"),
    "documents": lambda: os.path.join(os.path.expanduser("~"), "Documents"),
    "pictures":  lambda: os.path.join(os.path.expanduser("~"), "Pictures"),
}


def resolve_folder_path(folder: str) -> str:
    raw = (folder or "Downloads").strip().strip('"').strip("'")
    key = raw.lower()
    if key in SHORTCUT_FOLDERS:
        return SHORTCUT_FOLDERS[key]()
    return os.path.abspath(os.path.expanduser(raw))


def classify_extension(ext: str) -> str:
    e = ext.lower()
    for cat, exts in CATEGORIES.items():
        if e in exts:
            return cat
    return "Other"


def _unique_dest(dest_dir: str, filename: str) -> str:
    base, ext = os.path.splitext(filename)
    candidate = os.path.join(dest_dir, filename)
    n = 1
    while os.path.exists(candidate):
        candidate = os.path.join(dest_dir, f"{base} ({n}){ext}")
        n += 1
    return candidate


def organize_folder(
    folder: str,
    *,
    undo_log_path: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Organize loose top-level files in `folder` into clean category subfolders.

    Skips hidden/system files (`desktop.ini`, `.lnk` shortcuts on Desktop, temp `.crdownload`/`.part`).
    Never deletes files; saves an undo manifest to `undo_log_path`.
    """
    target_dir = resolve_folder_path(folder)
    if not os.path.isdir(target_dir):
        return {"ok": False, "error": f"Folder not found: {target_dir}"}

    skip_names = {"desktop.ini", "thumbs.db"}
    skip_exts = {".lnk", ".url", ".tmp", ".crdownload", ".part"}

    planned: list[tuple[str, str, str]] = []  # (src, dst, category)
    counts: dict[str, int] = {}

    for entry in os.scandir(target_dir):
        if not entry.is_file():
            continue
        name = entry.name
        if name.startswith(".") or name.lower() in skip_names:
            continue
        _, ext = os.path.splitext(name)
        if ext.lower() in skip_exts:
            continue
        cat = classify_extension(ext)
        cat_dir = os.path.join(target_dir, cat)
        dst = _unique_dest(cat_dir, name) if not dry_run else os.path.join(cat_dir, name)
        planned.append((entry.path, dst, cat))
        counts[cat] = counts.get(cat, 0) + 1

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "folder": target_dir,
            "files_to_move": len(planned),
            "by_category": counts,
        }

    moved: list[dict[str, str]] = []
    errors: list[str] = []
    for src, _dst_est, cat in planned:
        cat_dir = os.path.join(target_dir, cat)
        os.makedirs(cat_dir, exist_ok=True)
        dst = _unique_dest(cat_dir, os.path.basename(src))
        try:
            shutil.move(src, dst)
            moved.append({"from": src, "to": dst, "category": cat})
        except Exception as exc:
            errors.append(f"{os.path.basename(src)}: {exc}")

    if moved:
        try:
            parent = os.path.dirname(undo_log_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(undo_log_path, "w", encoding="utf-8") as f:
                json.dump({"folder": target_dir, "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"), "moves": moved}, f, indent=2)
        except Exception:
            pass

    return {
        "ok": True,
        "folder": target_dir,
        "moved_count": len(moved),
        "by_category": counts,
        "errors": errors[:5],
        "can_undo": bool(moved),
    }


def undo_last_organize(undo_log_path: str) -> dict[str, Any]:
    """Restore every file moved by the last `organize_folder` run back to its original path."""
    if not os.path.exists(undo_log_path):
        return {"ok": False, "error": "No previous organize operation to undo."}
    try:
        with open(undo_log_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        return {"ok": False, "error": f"Could not read undo log: {exc}"}

    moves = data.get("moves") or []
    restored = 0
    errors: list[str] = []
    for m in reversed(moves):
        src_now = m.get("to")
        orig = m.get("from")
        if src_now and orig and os.path.exists(src_now) and not os.path.exists(orig):
            try:
                shutil.move(src_now, orig)
                restored += 1
            except Exception as exc:
                errors.append(str(exc))

    try:
        os.remove(undo_log_path)
    except OSError:
        pass
    return {"ok": True, "restored_count": restored, "folder": data.get("folder", ""), "errors": errors[:5]}
