"""Command normalization and sensitive-action safety classifier."""

from __future__ import annotations

import re

SENSITIVE_TARGET_RE = re.compile(
    r"\b(pay|buy|purchase|checkout|place order|confirm order|order now|delete|remove|trash|uninstall|"
    r"format|erase|send|submit|publish|post|tweet|sign in|log in|login|password|passcode|otp|pin|"
    r"credit card|card number|cvv|transfer|withdraw|shutdown|restart|don't save|dont save|discard)\b",
    re.IGNORECASE,
)

SENSITIVE_COMBOS = frozenset({"alt+f4", "ctrl+shift+delete", "win+l", "ctrl+alt+delete"})

HARD_BLOCK_RE = re.compile(
    r"\b(bank\s*password|net\s*banking\s*pin|wire\s*transfer|bank\s*transfer|upi\s*pin|atm\s*pin|"
    r"bypass\s*captcha|solve\s*captcha|bypass\s*security|disable\s*antivirus|format\s*c:)\b",
    re.IGNORECASE,
)


def detect_hard_blocked_action(raw_line: str) -> str | None:
    """Hard guardrail: actions SkyPilot will NEVER perform autonomously (bank passwords/transfers,
    bypassing CAPTCHAs/security, destructive disk formats). Always hand off to the user instead."""
    if not raw_line:
        return None
    if HARD_BLOCK_RE.search(raw_line):
        return (
            "Hard guardrail: SkyPilot never enters bank passwords/PINs, executes bank transfers, "
            "or bypasses security/CAPTCHAs. Please handle this step directly."
        )
    return None


def detect_sensitive_action(raw_line: str) -> str | None:
    """Return a human-readable warning string if `raw_line` looks sensitive, else None."""
    low = (raw_line or "").strip().lower()
    if not low:
        return None
    for combo in SENSITIVE_COMBOS:
        if combo in low:
            return f"Press {combo.upper()}"
    if SENSITIVE_TARGET_RE.search(raw_line):
        return raw_line.strip()
    return None


def normalize_command_line(line: str, frame_w: int = 1280, frame_h: int = 720) -> str:
    """Normalize common model syntax variations into valid Freefall command grammar.

    - Converts `scroll down [N]` / `scroll up [N]` to `scroll CX CY 0 -N/+N`
    - Adds missing `@` prefix on pointer targets: `click "Search"` -> `click @"Search"`
    - Adds missing `@` prefix on second target of `drag "A" "B"` -> `drag @"A" @"B"`
    """
    s = (line or "").strip()
    if not s:
        return s

    m_sd = re.match(r"^scroll\s+(down|up)\s*(\d+)?$", s, re.IGNORECASE)
    if m_sd:
        direction = m_sd.group(1).lower()
        amt = int(m_sd.group(2) or 6)
        dy = -amt if direction == "down" else amt
        return f"scroll {frame_w // 2} {frame_h // 2} 0 {dy}"

    m_no_at = re.match(r'^(click|double|right|move|scroll|drag)\s+("[^"]+"|\'[^\']+\')(.*)$', s, re.IGNORECASE)
    if m_no_at:
        verb, quoted, rest = m_no_at.groups()
        s = f"{verb} @{quoted}{rest}"
        if verb.lower() == "drag":
            s = re.sub(r'(\s+)("[^"]+"|\'[^\']+\')', r"\1@\2", s)
    return s


def frame_to_screen(x: int, y: int, frame_w: int, frame_h: int, screen_w: int, screen_h: int) -> tuple[int, int]:
    """Scale coordinates from captured frame space (e.g. 1280x720) to display pixels (e.g. 1920x1080)."""
    if not frame_w or not frame_h:
        return x, y
    return int(round(x * (screen_w / frame_w))), int(round(y * (screen_h / frame_h)))
