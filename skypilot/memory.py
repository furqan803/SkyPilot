"""Persistent multi-task workspace memory with multi-step checklists across Windows apps."""

from __future__ import annotations

import json
import os
import time
from typing import Any


class TaskMemory:
    """Tracks concurrent background & active multi-step tasks per app so SkyPilot
    completes every step of an instruction and resumes right where it left off."""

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

    def start(
        self,
        app: str,
        title: str,
        step: str = "",
        steps: list[str] | None = None,
    ) -> dict[str, Any]:
        for t in self.tasks:
            if t.get("status") == "active" and t.get("app", "").lower() != (app or "").lower():
                t["status"] = "background"
        existing = self.find_by_app(app)
        if existing and (not title or title.lower() == existing.get("title", "").lower()):
            existing["status"] = "active"
            if step:
                existing["step"] = step
            if steps:
                existing["remaining_steps"] = list(steps)
            existing["updated"] = time.strftime("%H:%M:%S")
            self._save()
            return existing
        rem = list(steps) if steps else ([step] if step else [])
        item = {
            "id": len(self.tasks) + 1,
            "app": app or "Desktop",
            "title": title or f"Work in {app or 'Desktop'}",
            "step": step or (rem[0] if rem else "Started"),
            "completed_steps": [],
            "remaining_steps": rem,
            "status": "active",
            "updated": time.strftime("%H:%M:%S"),
        }
        self.tasks.append(item)
        self._save()
        return item

    def update(
        self,
        app: str,
        step: str = "",
        status: str = "",
        title: str = "",
        completed_step: str = "",
        remaining_steps: list[str] | None = None,
    ) -> dict[str, Any]:
        t = self.find_by_app(app)
        if not t:
            return self.start(app, title or f"Work in {app}", step, steps=remaining_steps)
        if step:
            t["step"] = step
        if status:
            t["status"] = status
        if title:
            t["title"] = title
        if completed_step:
            done_list = t.setdefault("completed_steps", [])
            if completed_step not in done_list:
                done_list.append(completed_step)
            rem = t.setdefault("remaining_steps", [])
            t["remaining_steps"] = [r for r in rem if r.lower() != completed_step.lower()]
        if remaining_steps is not None:
            t["remaining_steps"] = list(remaining_steps)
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
            t["remaining_steps"] = []
            t["updated"] = time.strftime("%H:%M:%S")
            self._save()
        return t

    def clear_all(self) -> None:
        self.tasks.clear()
        self._save()

    def active_list(self) -> list[dict[str, Any]]:
        return [t for t in self.tasks if t.get("status") != "done"]

    def pending_digest(self) -> list[dict[str, Any]]:
        """Compact reminder of unfinished steps injected into tool results so tasks always finish."""
        out = []
        for t in self.active_list()[-4:]:
            out.append(
                {
                    "app": t["app"],
                    "status": t["status"],
                    "title": t["title"],
                    "current_step": t.get("step", ""),
                    "remaining_steps": t.get("remaining_steps", []),
                }
            )
        return out

    def summary_text(self) -> str:
        act = self.active_list()
        if not act:
            return "(none yet)"
        lines = []
        for t in act[-8:]:
            rem = t.get("remaining_steps") or []
            rem_str = f" | remaining: {', '.join(rem)}" if rem else ""
            lines.append(f"- [{t['status'].upper()}] {t['app']}: {t['title']} (step: {t['step']}{rem_str})")
        return "\n".join(lines)
