"""Speaks an episode's lines and times them: python why/voice.py <episode dir>/<name> [voice]

Reads name.json ({"lines": [[key, text, pause after], ...]}), writes name.wav and adds "times", "words" and "total" to the json.
The whole script is read in one go and left as it was read. With GEMINI_API_KEY it is the island's narrator, made the same way: the same
voice, instructions and mastering. It uses the free quota that the island shares, so record after the island's last run of the day.
Without the key it is Kokoro, which runs here."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from autopilot import voice as V  # noqa: E402

LEAD, RATE = 0.12, 48000


def read_aloud(text: str, out: Path, voice: str) -> None:
    if os.environ.get("GEMINI_API_KEY"):
        V.gemini(text, voice, out, os.environ.get("VOICE_STYLE") or V.STYLE)   # the island's own instructions, so it is the same narrator
        return
    from kokoro_onnx import Kokoro
    d = V._kokoro_dir()
    audio, rate = Kokoro(str(d / V.KOKORO_FILES[0]), str(d / V.KOKORO_FILES[1])).create(text, voice=voice, speed=1.0, lang="en-us")
    sf.write(out, audio, rate)


def lay_out(audio: np.ndarray, said: list, lines: list) -> tuple[np.ndarray, list, list, float]:
    """Times every line and word. The recording itself is never cut or padded between lines: that made it sound choppy. The shots follow the
    reading, and only the end gets the last line's pause. Returns audio, times, words and length."""
    times, words, i = [], [], 0
    for key, text, _ in lines:
        n = len(text.split())
        part = said[i:i + n]
        words += [[w, round(LEAD + s, 3), round(LEAD + e, 3)] for w, (s, e) in zip(text.split(), part)]
        times.append([key, round(LEAD + part[0][0], 3), round(LEAD + part[-1][1], 3)])
        i += n
    total = round(times[-1][2] + lines[-1][2], 2)
    out = np.zeros(int(total * RATE))
    clip = audio[:max(0, out.size - int(LEAD * RATE))].copy()
    fade = min(clip.size, int(0.05 * RATE))
    clip[clip.size - fade:] *= np.linspace(1, 0, fade)
    out[int(LEAD * RATE):int(LEAD * RATE) + clip.size] = clip
    return out, times, words, total


def speak(base: Path, voice: str = "") -> None:
    ep = json.loads(base.with_suffix(".json").read_text())
    voice = voice or ep.get("voice") or ("Puck" if os.environ.get("GEMINI_API_KEY") else "am_fenrir")
    text = " ".join(t for _, t, _ in ep["lines"])
    with tempfile.TemporaryDirectory() as tmp:
        raw, clean, wav = Path(tmp) / "raw.wav", Path(tmp) / "clean.mp3", Path(tmp) / "clean.wav"
        read_aloud(text, raw, voice)
        V.master(raw, clean)
        said = [(w.start, w.end) for w in V.align(clean, text)]
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(clean), "-ac", "1", "-ar", str(RATE), str(wav)], check=True)
        audio, _ = sf.read(wav)
    audio, ep["times"], ep["words"], ep["total"] = lay_out(audio, said, ep["lines"])
    ep["voice"] = voice
    sf.write(base.with_suffix(".wav"), audio, RATE)
    base.with_suffix(".json").write_text(json.dumps(ep))
    print(f"{voice}: {ep['total']} seconds")


def retime(base: Path) -> None:
    """Speeds lines of a recording up or down, at the same pitch: "tempo" in the json, such as {"all": 1.08, "end": 0.8}."""
    ep = json.loads(base.with_suffix(".json").read_text())
    tempo = ep.get("tempo") or {}
    if not tempo:   # leave the recording exactly as it is
        return
    audio, rate = sf.read(base.with_suffix(".wav"))
    parts, times, words, at, was, n = [], [], [], 0.0, 0.0, 0
    for (key, begin, end), (_, text, _) in zip(ep["times"], ep["lines"]):
        speed = tempo.get(key, tempo.get("all", 1))
        gap = audio[int(was * rate):int(begin * rate)]
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.wav", Path(tmp) / "b.wav"
            sf.write(a, audio[int(begin * rate):int(end * rate)], rate)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(a), "-af", f"atempo={speed}", "-ar", str(rate), str(b)], check=True)
            clip, _ = sf.read(b)
        at += len(gap) / rate
        count = len(text.split())
        words += [[w, round(at + (s - begin) / speed, 3), round(at + (e - begin) / speed, 3)] for w, s, e in ep["words"][n:n + count]]
        times.append([key, round(at, 3), round(at + len(clip) / rate, 3)])
        parts += [gap, clip]
        at, was, n = at + len(clip) / rate, end, n + count
    parts.append(audio[int(was * rate):])
    audio = np.concatenate(parts)
    sf.write(base.with_suffix(".wav"), audio, rate)
    ep.update(times=times, words=words, total=round(len(audio) / rate, 2))
    base.with_suffix(".json").write_text(json.dumps(ep))
    print(f"with its tempo: {ep['total']} seconds")


if __name__ == "__main__":
    if sys.argv[1] == "--retime":
        retime(Path(sys.argv[2]))
    else:
        speak(Path(sys.argv[1]), *sys.argv[2:3])
