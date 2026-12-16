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


KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")


def _kokoro_dir() -> Path:
    d = Path(env("KOKORO_DIR", str(Path.home() / ".cache" / "kokoro")))
    d.mkdir(parents=True, exist_ok=True)
    for name in KOKORO_FILES:
        f = d / name
        if not f.exists():
            print(f"[voice] downloading {name}")
            with requests.get(KOKORO_URL + name, stream=True, timeout=600) as r:
                r.raise_for_status()
                with open(f.with_suffix(".part"), "wb") as fh:
                    for chunk in r.iter_content(1 << 20):
                        fh.write(chunk)
            f.with_suffix(".part").rename(f)
    return d


def kokoro(text: str, voice: str, out_mp3: Path, speed: float = 1.0) -> list[Word]:
    """Free, open-source (Apache 2.0) voice. Synthesizes sentence by sentence so
    caption timings can be spread across each sentence's real duration."""
    import numpy as np
    import soundfile as sf
    from kokoro_onnx import Kokoro

    d = _kokoro_dir()
    k = Kokoro(str(d / KOKORO_FILES[0]), str(d / KOKORO_FILES[1]))
    sentences = [m for m in re.finditer(r"[^.!?]+[.!?]*", text) if m.group().strip()]
    chunks, words, t = [], [], 0.15
    sr = 24000
    gap = np.zeros(int(0.12 * sr), dtype=np.float32)
    chunks.append(np.zeros(int(0.15 * sr), dtype=np.float32))
    for m in sentences:
        sent = m.group()
        audio, sr = k.create(sent.strip(), voice=voice, speed=speed, lang="en-us")
        dur = len(audio) / sr
        toks = list(re.finditer(r"\S+", sent))
        weights = [len(w.group()) + 2 for w in toks]
        total_w = sum(weights) or 1
        # leave a little lead-in and tail inside each clip
        usable, cursor = dur * 0.92, t + dur * 0.04
        for w, wt in zip(toks, weights):
            span = usable * wt / total_w
            words.append(Word(w.group(), cursor, cursor + span, m.start() + w.start()))
            cursor += span
        chunks += [audio.astype(np.float32), gap]
        t += dur + len(gap) / sr
    wav = out_mp3.with_suffix(".wav")
    sf.write(wav, np.concatenate(chunks), sr)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "160k", str(out_mp3)], check=True)
    return words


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


def synthesize(text: str, voice_id: str, out_mp3: Path, kokoro_voice: str = "am_michael",
               kokoro_speed: float = 1.0) -> list[Word]:
    """ElevenLabs when a key and voice id are set, otherwise the free Kokoro voice."""
    if env("ELEVENLABS_API_KEY") and voice_id and voice_id != "CHANGE_ME":
        words = elevenlabs(text, voice_id, out_mp3)
    elif env("VOICE") != "silent":
        try:
            words = kokoro(text, kokoro_voice, out_mp3, kokoro_speed)
        except Exception as exc:
            print(f"[voice] Kokoro failed ({exc}), using a silent placeholder track")
            words = placeholder(text, out_mp3)
    else:
        words = placeholder(text, out_mp3)
    out_mp3.with_suffix(".words.json").write_text(json.dumps([w.__dict__ for w in words]))
    return words


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())
