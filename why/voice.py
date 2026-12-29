"""Speaks an episode's lines and times them: python why/voice.py <episode dir>/<name> [voice]

Reads name.json ({"lines": [[key, text, pause after], ...]}), writes name.wav and adds "times", "words" and "total" to the json.
The whole script is read in one go, so it flows, and the pauses are made longer afterwards where a shot needs it. With GEMINI_API_KEY
it is one of Google's voices, on the free quota that the island channel shares: record after the island's second run of the day.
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
STYLE = ("Smooth, warm and relaxed: a friend with a lovely easy voice telling you something fun, close to the microphone. Every sentence flows into "
         "the next in one connected line, with soft word endings, gentle ups and downs and a smile on the jokes. Easy, even pace from the first "
         "word to the last. Never choppy, never shouting, never an announcer.")
SMOOTH = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.12,highpass=f=65,equalizer=f=180:t=q:w=1:g=1.5,"
          "equalizer=f=3200:t=q:w=1:g=-1,deesser=i=0.35,acompressor=threshold=-22dB:ratio=2:attack=20:release=220:makeup=1.5,loudnorm=I=-14:TP=-1.5:LRA=9")


def read_aloud(text: str, out: Path, voice: str) -> None:
    if os.environ.get("GEMINI_API_KEY"):
        V.gemini(text, voice, out, STYLE)
        return
    from kokoro_onnx import Kokoro
    d = V._kokoro_dir()
    audio, rate = Kokoro(str(d / V.KOKORO_FILES[0]), str(d / V.KOKORO_FILES[1])).create(text, voice=voice, speed=1.0, lang="en-us")
    sf.write(out, audio, rate)


def quiet_spot(audio: np.ndarray, a: float, b: float) -> int:
    """The quietest moment between two words, where a cut can't be heard."""
    n = int(0.02 * RATE)
    spots = range(int(a * RATE), max(int(a * RATE) + 1, int(b * RATE) - n), n // 4)
    return min(spots, key=lambda i: float(np.abs(audio[i:i + n]).mean())) + n // 2


def lay_out(audio: np.ndarray, starts: list[float], lines: list) -> tuple[np.ndarray, list, list, float]:
    """Makes the pauses between lines as long as the shots need, and leaves the reader's own longer ones alone, so the reading keeps its
    flow. Returns audio, times, words and length."""
    counts = [len(text.split()) for _, text, _ in lines]
    first = [sum(counts[:i]) for i in range(len(lines))]
    loud = np.abs(audio) > 0.02
    cuts = [0] + [quiet_spot(audio, max(starts[i - 1] + 0.12, starts[i] - 0.7), starts[i]) for i in first[1:]] + [len(audio)]
    parts, times, words, at = [np.zeros(int(LEAD * RATE))], [], [], LEAD
    for (key, text, pause), i, n, a, b in zip(lines, first, counts, cuts, cuts[1:]):
        heard = np.where(loud[a:b])[0]
        a, end = a + max(0, heard[0] - int(0.05 * RATE)), a + min(b - a, heard[-1] + int(0.22 * RATE))   # breath and tail stay in
        gap = max(pause, min(pause + 0.25, (b - end) / RATE + 0.1))
        b = end
        clip = audio[a:b].copy()
        fade = np.linspace(0, 1, int(0.03 * RATE))
        clip[:len(fade)] *= fade
        tail = np.linspace(1, 0, int(0.12 * RATE))
        clip[-len(tail):] *= tail
        length = len(clip) / RATE
        begin = [min(max(0.0, s - a / RATE), length) for s in starts[i:i + n]] + [length]
        words += [[w, round(at + s, 3), round(at + max(s + 0.08, min(e, s + 0.9)), 3)] for w, s, e in zip(text.split(), begin, begin[1:])]
        times.append([key, round(at, 3), round(at + length, 3)])
        parts += [clip, np.zeros(int(gap * RATE))]
        at += length + int(gap * RATE) / RATE
    return np.concatenate(parts), times, words, round(at, 2)


def speak(base: Path, voice: str = "") -> None:
    ep = json.loads(base.with_suffix(".json").read_text())
    voice = voice or ep.get("voice") or ("Puck" if os.environ.get("GEMINI_API_KEY") else "am_fenrir")
    text = " ".join(t for _, t, _ in ep["lines"])
    with tempfile.TemporaryDirectory() as tmp:
        raw, clean, wav = Path(tmp) / "raw.wav", Path(tmp) / "clean.mp3", Path(tmp) / "clean.wav"
        read_aloud(text, raw, voice)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af", SMOOTH, "-ar", str(RATE), "-b:a", "256k", str(clean)], check=True)
        starts = [w.start for w in V.align(clean, text)]
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(clean), "-ac", "1", "-ar", str(RATE), str(wav)], check=True)
        audio, _ = sf.read(wav)
    audio, ep["times"], ep["words"], ep["total"] = lay_out(audio, starts, ep["lines"])
    ep["voice"] = voice
    sf.write(base.with_suffix(".wav"), audio, RATE)
    base.with_suffix(".json").write_text(json.dumps(ep))
    print(f"{voice}: {ep['total']} seconds")


def retime(base: Path) -> None:
    """Speeds lines of a recording up or down, at the same pitch: "tempo" in the json, such as {"all": 1.08, "end": 0.8}."""
    ep = json.loads(base.with_suffix(".json").read_text())
    tempo = ep.get("tempo") or {}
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
