"""One-click GitHub Auto-Updater for SkyPilot on Windows.

Works for BOTH:
- Git clones (`git pull --ff-only origin main`)
- Non-technical ZIP downloads (downloads latest `main.zip` from GitHub and updates code files
  in-place while 100% preserving saved API keys, settings, tasks, and `.venv` / `pylibs`!)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

REPO_OWNER = "furqan803"
REPO_NAME = "SkyPilot"
BRANCH = "main"
GITHUB_ATOM_URL = f"https://github.com/{REPO_OWNER}/{REPO_NAME}/commits/{BRANCH}.atom"
GITHUB_REPO_URL = f"https://github.com/{REPO_OWNER}/{REPO_NAME}.git"
GITHUB_ZIP_URL = f"https://github.com/{REPO_OWNER}/{REPO_NAME}/archive/refs/heads/{BRANCH}.zip"

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION_FILE = os.path.join(REPO_DIR, ".skypilot_commit")

# Never overwrite user secrets, virtualenvs, or local runtime files during ZIP updates
PROTECTED_TOP_NAMES = {
    ".git",
    ".venv",
    "venv",
    "pylibs",
    "runs",
    "model-config.ps1",
    ".env",
    "tasks.json",
    "skydive.log",
    "skypilot-settings.json",
}


def get_local_commit(repo_dir: str = REPO_DIR) -> str:
    """Return local commit SHA (from git if available, else `.skypilot_commit`)."""
    if os.path.isdir(os.path.join(repo_dir, ".git")):
        try:
            r = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=repo_dir,
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except Exception:
            pass
    vfile = os.path.join(repo_dir, ".skypilot_commit")
    if os.path.exists(vfile):
        try:
            return open(vfile, "r", encoding="utf-8").read().strip()
        except Exception:
            pass
    return ""


def _fetch_latest_from_atom() -> tuple[str, str, str]:
    """Read latest commit SHA, title, and date from GitHub's public Atom feed (no API rate limit!)."""
    req = urllib.request.Request(
        GITHUB_ATOM_URL,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SkyPilot/1.2"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    entry = root.find("a:entry", ns)
    if entry is None:
        raise RuntimeError("No commits found in feed")
    entry_id = (entry.findtext("a:id", default="", namespaces=ns) or "").strip()
    m = re.search(r"([0-9a-f]{40})", entry_id, re.IGNORECASE)
    sha = m.group(1) if m else entry_id.split("/")[-1]
    title = (entry.findtext("a:title", default="", namespaces=ns) or "").strip().splitlines()[0]
    date = (entry.findtext("a:updated", default="", namespaces=ns) or "")[:10]
    return sha, title, date


def _fetch_latest_from_git() -> tuple[str, str, str]:
    """Fallback: query remote HEAD via `git ls-remote` (no API rate limit)."""
    r = subprocess.run(
        ["git", "ls-remote", GITHUB_REPO_URL, f"refs/heads/{BRANCH}"],
        capture_output=True,
        text=True,
        timeout=10,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if r.returncode == 0 and r.stdout.strip():
        sha = r.stdout.strip().split()[0]
        return sha, "Latest update on GitHub", ""
    raise RuntimeError(r.stderr.strip() or "git ls-remote failed")


def check_for_updates(repo_dir: str = REPO_DIR) -> dict[str, Any]:
    """Check GitHub for the latest commit on `main` without hitting GitHub REST API rate limits."""
    local_sha = get_local_commit(repo_dir)
    remote_sha = ""
    commit_msg = ""
    commit_date = ""
    last_err = ""

    for fetcher in (_fetch_latest_from_atom, _fetch_latest_from_git):
        try:
            remote_sha, commit_msg, commit_date = fetcher()
            if remote_sha:
                break
        except Exception as exc:
            last_err = str(exc)[:110]

    if not remote_sha:
        return {"ok": False, "error": last_err or "Unable to reach GitHub"}

    up_to_date = bool(local_sha and remote_sha and local_sha.lower() == remote_sha.lower())
    return {
        "ok": True,
        "up_to_date": up_to_date,
        "local_sha": local_sha[:7] if local_sha else "zip",
        "remote_sha": remote_sha[:7],
        "full_remote_sha": remote_sha,
        "message": commit_msg[:90],
        "date": commit_date,
    }


def apply_update(repo_dir: str = REPO_DIR) -> dict[str, Any]:
    """Update SkyPilot in-place without deleting user settings, API keys, or `.venv`."""
    info = check_for_updates(repo_dir)
    if not info.get("ok"):
        return info
    if info.get("up_to_date"):
        return {"ok": True, "updated": False, "message": f"Already up to date ({info['remote_sha']})!"}

    # Path 1: Git repository -> fast `git pull`
    if os.path.isdir(os.path.join(repo_dir, ".git")):
        try:
            r = subprocess.run(
                ["git", "pull", "--ff-only", "origin", BRANCH],
                cwd=repo_dir,
                capture_output=True,
                text=True,
                timeout=30,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if r.returncode == 0:
                return {
                    "ok": True,
                    "updated": True,
                    "method": "git",
                    "remote_sha": info["remote_sha"],
                    "message": f"Updated to {info['remote_sha']}: {info['message']}",
                }
        except Exception:
            pass

    # Path 2: ZIP download install (non-technical users) -> overlay code files safely
    try:
        with tempfile.TemporaryDirectory(prefix="skypilot_upd_") as tmp:
            zip_path = os.path.join(tmp, "main.zip")
            req = urllib.request.Request(GITHUB_ZIP_URL, headers={"User-Agent": "SkyPilot-Updater/1.2"})
            with urllib.request.urlopen(req, timeout=30) as resp, open(zip_path, "wb") as out:
                shutil.copyfileobj(resp, out)

            extract_dir = os.path.join(tmp, "extracted")
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(extract_dir)

            # GitHub archives wrap everything inside `SkyPilot-main/`
            roots = [os.path.join(extract_dir, d) for d in os.listdir(extract_dir)]
            src_root = next((p for p in roots if os.path.isdir(p)), extract_dir)

            updated_files = 0
            for name in os.listdir(src_root):
                if name in PROTECTED_TOP_NAMES:
                    continue
                src = os.path.join(src_root, name)
                dst = os.path.join(repo_dir, name)
                if os.path.isdir(src):
                    shutil.copytree(src, dst, dirs_exist_ok=True)
                    updated_files += 1
                else:
                    shutil.copy2(src, dst)
                    updated_files += 1

            if info.get("full_remote_sha"):
                with open(os.path.join(repo_dir, ".skypilot_commit"), "w", encoding="utf-8") as f:
                    f.write(info["full_remote_sha"])

            return {
                "ok": True,
                "updated": True,
                "method": "zip",
                "files": updated_files,
                "remote_sha": info["remote_sha"],
                "message": f"Updated in-place to {info['remote_sha']} ({updated_files} items). Your API keys & settings were preserved!",
            }
    except Exception as exc:
        return {"ok": False, "error": f"Update failed: {str(exc)[:110]}"}


def main() -> None:
    print("Checking GitHub for SkyPilot updates...")
    res = apply_update()
    if res.get("ok"):
        print(res.get("message", "Done."))
    else:
        print("Error:", res.get("error", "Unknown error"))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
