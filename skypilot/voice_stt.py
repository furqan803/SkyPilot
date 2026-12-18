"""Universal Speech-to-Text & Spoken Reply (TTS) for Custom API and OpenRouter models.

3-Tier automatic Speech-to-Text cascade (so voice ALWAYS works, even with zero cloud STT keys!):
  1. Google Gemini STT (if GEMINI_API_KEY is configured — fast & multilingual)
  2. OpenAI Whisper STT (if OPENAI_API_KEY is configured)
  3. Built-in Windows Offline Speech Recognition (`System.Speech.Recognition`) — 100% free, zero key!

Plus non-blocking Windows TTS (`System.Speech.Synthesis`) for spoken replies when Voice ON is active.
"""

from __future__ import annotations

import array
import asyncio
import math
import os
import re
import subprocess
import tempfile
import wave
from typing import Any

from freefall.audio.stt import make_stt


def pcm_rms(chunk: bytes) -> float:
    if not chunk:
        return 0.0
    samples = array.array("h")
    samples.frombytes(chunk[: len(chunk) // 2 * 2])
    if not samples:
        return 0.0
    acc = 0.0
    for s in samples:
        acc += s * s
    return math.sqrt(acc / len(samples))


def write_wav_file(path: str, pcm: bytes, rate: int = 16000) -> None:
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)


def transcribe_windows_offline(pcm: bytes, rate: int = 16000) -> str:
    """Offline Windows Speech Recognition fallback using built-in .NET System.Speech."""
    fd, wav_path = tempfile.mkstemp(prefix="skypilot_stt_", suffix=".wav")
    os.close(fd)
    try:
        write_wav_file(wav_path, pcm, rate)
        ps = (
            "Add-Type -AssemblyName System.Speech; "
            "$e = New-Object System.Speech.Recognition.SpeechRecognitionEngine; "
            "$e.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
            f"$e.SetInputToWaveFile('{wav_path}'); "
            "$out = @(); "
            "while ($true) { $r = $e.Recognize(); if ($null -eq $r) { break }; $out += $r.Text }; "
            "$e.Dispose(); "
            "Write-Output ($out -join ' ')"
        )
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=12,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return (res.stdout or "").strip()
    except Exception:
        return ""
    finally:
        try:
            os.remove(wav_path)
        except OSError:
            pass


def select_stt_backend_label(settings: dict[str, Any]) -> str:
    if (settings.get("gemini_api_key") or os.environ.get("GEMINI_API_KEY") or "").strip():
        return "Gemini STT"
    if (settings.get("openai_api_key") or os.environ.get("OPENAI_API_KEY") or "").strip():
        return "OpenAI Whisper"
    return "Windows Offline Speech"


async def transcribe_pcm_smart(pcm: bytes, rate: int, settings: dict[str, Any], cfg) -> tuple[str, str]:
    """Transcribe raw 16-bit mono PCM audio using best available STT tier.

    Returns (transcript_text, backend_used_label).
    """
    gem_key = (settings.get("gemini_api_key") or os.environ.get("GEMINI_API_KEY") or "").strip()
    oai_key = (settings.get("openai_api_key") or os.environ.get("OPENAI_API_KEY") or "").strip()

    if gem_key:
        os.environ["GEMINI_API_KEY"] = gem_key
        try:
            if not getattr(cfg, "stt_language", ""):
                cfg.stt_language = "en"
            stt = make_stt("gemini:gemini-3.1-flash-lite", cfg)
            txt = (await stt.transcribe(pcm, rate)).strip()
            if txt and not re.fullmatch(r"[\d:\.\s]+", txt):
                return txt, "Gemini STT"
        except Exception:
            pass

    if oai_key:
        os.environ["OPENAI_API_KEY"] = oai_key
        try:
            stt = make_stt("openai:gpt-4o-mini-transcribe", cfg)
            txt = (await stt.transcribe(pcm, rate)).strip()
            if txt:
                return txt, "OpenAI Whisper"
        except Exception:
            pass

    # Fallback: 100% free built-in Windows Offline Speech Recognition
    txt = await asyncio.to_thread(transcribe_windows_offline, pcm, rate)
    return txt.strip(), "Windows Offline Speech"


def speak_windows_tts(text: str) -> None:
    """Speak a short reply cleanly through Windows built-in SpeechSynthesizer (non-blocking helper)."""
    clean = re.sub(r"[\r\n]+", " ", (text or "").strip())[:240]
    if not clean:
        return
    safe = clean.replace("'", "''")
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate = 1; "
        f"$s.Speak('{safe}'); "
        "$s.Dispose()"
    )
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-Command", ps],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        pass
