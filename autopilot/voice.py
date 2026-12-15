"""Turns the narration into speech plus word-level timings."""
from __future__ import annotations

import base64
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import requests

from .config import env


@dataclass
class Word:
    text: str
    start: float
    end: float
    char_start: int  # index into the narration string


def _words_from_alignment(text: str, chars: list[str], starts: list[float], ends: list[float]) -> list[Word]:
    words: list[Word] = []
    for m in re.finditer(r"\S+", text):
        a, b = m.start(), m.end() - 1
        if a >= len(starts):
            break
        b = min(b, len(ends) - 1)
        words.append(Word(m.group(), starts[a], ends[b], a))
    return words


def elevenlabs(text: str, voice_id: str, out_mp3: Path) -> list[Word]:
    key = env("ELEVENLABS_API_KEY")
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps",
        headers={"xi-api-key": key, "Content-Type": "application/json"},
        json={
            "text": text,
            "model_id": env("ELEVENLABS_MODEL", "eleven_multilingual_v2"),
            "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.25, "speed": 1.08},
        },
        timeout=180,
    )
    r.raise_for_status()
    data = r.json()
    out_mp3.write_bytes(base64.b64decode(data["audio_base64"]))
    al = data.get("alignment") or data.get("normalized_alignment")
    return _words_from_alignment(text, al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"])


def placeholder(text: str, out_mp3: Path, wps: float = 2.8) -> list[Word]:
    """Silent track with estimated timings, for test runs without an ElevenLabs key."""
    words, t = [], 0.3
    for m in re.finditer(r"\S+", text):
        d = max(0.18, len(m.group()) / (wps * 5.2))
        words.append(Word(m.group(), t, t + d, m.start()))
        t += d + (0.25 if m.group()[-1] in ".?!" else 0.04)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
         "-t", f"{t + 0.5:.2f}", "-q:a", "9", str(out_mp3)],
        check=True,
    )
    return words


def synthesize(text: str, voice_id: str, out_mp3: Path) -> list[Word]:
    if env("ELEVENLABS_API_KEY"):
        words = elevenlabs(text, voice_id, out_mp3)
    else:
        print("[voice] no ELEVENLABS_API_KEY, using a silent placeholder track")
        words = placeholder(text, out_mp3)
    out_mp3.with_suffix(".words.json").write_text(json.dumps([w.__dict__ for w in words]))
    return words


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())
