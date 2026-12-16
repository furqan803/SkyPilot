"""Persistent multi-task workspace memory across Windows apps."""

from __future__ import annotations

import json
import os
import time
from typing import Any


class TaskMemory:
    """Tracks concurrent background & active tasks per app so SkyPilot resumes where it left off."""

    def __init__(self, path: str):
        self.path = path
        self.tasks: list[dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    self.tasks = data[-15:]
            except Exception:
                self.tasks = []

    def _save(self) -> None:
        try:
            parent = os.path.dirname(self.path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.tasks[-15:], f, indent=2)
        except Exception:
            pass

    def find_by_app(self, app: str) -> dict[str, Any] | None:
        q = (app or "").strip().lower()
        if not q:
            return None
        for t in reversed(self.tasks):
            if t.get("status") != "done" and (q in t.get("app", "").lower() or q in t.get("title", "").lower()):
                return t
        return None

    def start(self, app: str, title: str, step: str = "") -> dict[str, Any]:
        for t in self.tasks:
            if t.get("status") == "active" and t.get("app", "").lower() != (app or "").lower():
                t["status"] = "background"
        existing = self.find_by_app(app)
        if existing and (not title or title.lower() == existing.get("title", "").lower()):
            existing["status"] = "active"
            if step:
                existing["step"] = step
            existing["updated"] = time.strftime("%H:%M:%S")
            self._save()
            return existing
        item = {
            "id": len(self.tasks) + 1,
            "app": app or "Desktop",
            "title": title or f"Work in {app or 'Desktop'}",
            "step": step or "Started",
            "status": "active",
            "updated": time.strftime("%H:%M:%S"),
        }
        self.tasks.append(item)
        self._save()
        return item

    def update(self, app: str, step: str = "", status: str = "", title: str = "") -> dict[str, Any]:
        t = self.find_by_app(app)
        if not t:
            return self.start(app, title or f"Work in {app}", step)
        if step:
            t["step"] = step
        if status:
            t["status"] = status
        if title:
            t["title"] = title
        t["updated"] = time.strftime("%H:%M:%S")
        self._save()
        return t

    def switch_to(self, app: str) -> dict[str, Any] | None:
        for t in self.tasks:
            if t.get("status") == "active":
                t["status"] = "background"
        t = self.find_by_app(app)
        if t:
            t["status"] = "active"
            t["updated"] = time.strftime("%H:%M:%S")
            self._save()
        return t

    def mark_done(self, app: str) -> dict[str, Any] | None:
        t = self.find_by_app(app)
        if t:
            t["status"] = "done"
            t["updated"] = time.strftime("%H:%M:%S")
            self._save()
        return t

    def clear_all(self) -> None:
        self.tasks.clear()
        self._save()

    def active_list(self) -> list[dict[str, Any]]:
        return [t for t in self.tasks if t.get("status") != "done"]

    def summary_text(self) -> str:
        act = self.active_list()
        if not act:
            return "(none yet)"
        return "\n".join(
            f"- [{t['status'].upper()}] {t['app']}: {t['title']} (last step: {t['step']}, at {t['updated']})"
            for t in act[-8:]
        )
