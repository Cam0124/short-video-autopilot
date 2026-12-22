"""Turns the narration into speech plus word-level timings."""
from __future__ import annotations

import base64
import difflib
import json
import re
import subprocess
import tarfile
import tempfile
import time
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


# ---------------- Gemini voices ----------------

GEMINI_TTS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
STYLE = ("Energetic, playful storyteller recapping a wild game to a friend. Big smile, fast and punchy, "
         "real excitement on surprises, a conspiratorial hush before twists. Never a flat announcer read.")


def _tts_models() -> list[str]:
    """The usual voice model, then the others this key can use: the same voice exists on all of them, so they beat another narrator."""
    first = env("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models", timeout=30, params={"pageSize": 200},
                         headers={"x-goog-api-key": env("GEMINI_API_KEY")})
        names = [m["name"].split("/")[-1] for m in r.json().get("models", [])]
    except (requests.RequestException, ValueError):
        names = []
    return [first] + sorted((n for n in names if "tts" in n and n != first), reverse=True)[:3]


def gemini(text: str, voice: str, out_wav: Path, style: str = STYLE) -> None:
    """Google's expressive voices, on the free key."""
    problem = ""
    for k, model in enumerate(_tts_models()):
        try:
            return _gemini_once(model, text, voice, out_wav, style, (0, 20, 60, 120) if k == 0 else (0, 30))
        except RuntimeError as exc:
            problem = str(exc)
            print(f"[voice] {model}: {exc}")
    raise RuntimeError(problem)


def _gemini_once(model: str, text: str, voice: str, out_wav: Path, style: str, waits: tuple[int, ...]) -> None:
    body = {
        "model": model,
        "input": [{"type": "user_input", "content": [
            {"type": "text", "text": text, "annotations": [{"type": "speech_metadata", "style": style}]}]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }
    problem = ""
    for wait in waits:
        time.sleep(wait)
        try:
            r = requests.post(GEMINI_TTS_URL, headers={"x-goog-api-key": env("GEMINI_API_KEY")}, json=body, timeout=240)
        except (requests.Timeout, requests.ConnectionError) as exc:
            problem = type(exc).__name__
            continue
        if r.ok:
            for step in r.json().get("steps", []):
                for part in step.get("content", []) if step.get("type") == "model_output" else []:
                    if part.get("data"):
                        out_wav.write_bytes(base64.b64decode(part["data"]))
                        return
            problem = "no audio in the answer"
            continue
        problem = f"{r.status_code} {r.text[:200]}"
        if r.status_code not in (429, 500, 502, 503, 504):
            break
        print(f"[voice] Gemini answered {r.status_code}, retrying")
    raise RuntimeError(f"Gemini voice failed: {problem}")


# ---------------- word timing and mastering ----------------

ALIGN_NAME = "sherpa-onnx-nemo-ctc-en-conformer-small"
ALIGN_URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{ALIGN_NAME}.tar.bz2"


def _align_dir() -> Path:
    d = Path(env("KOKORO_DIR", str(Path.home() / ".cache" / "kokoro")))  # shares the cached model folder
    if not (d / ALIGN_NAME / "model.int8.onnx").exists():
        print("[voice] downloading the word-timing model")
        d.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "m.tar.bz2"
            with requests.get(ALIGN_URL, stream=True, timeout=600) as r:
                r.raise_for_status()
                with f.open("wb") as fh:
                    for chunk in r.iter_content(1 << 20):
                        fh.write(chunk)
            with tarfile.open(f) as t:
                t.extractall(d, filter="data")
    return d / ALIGN_NAME


def _heard(audio: Path) -> list[tuple[str, float]]:
    """What a small speech recognizer hears: (word, start time)."""
    import numpy as np
    import sherpa_onnx

    d = _align_dir()
    rec = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(model=str(d / "model.int8.onnx"), tokens=str(d / "tokens.txt"), num_threads=2)
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(audio), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    st = rec.create_stream()
    st.accept_waveform(16000, np.frombuffer(pcm, dtype=np.float32))
    rec.decode_stream(st)
    out: list[tuple[str, float]] = []
    for tok, t in zip(st.result.tokens, st.result.timestamps):
        if tok[:1] in (" ", "\u2581") or not out:
            out.append((tok.strip(" \u2581"), t))
        else:
            out[-1] = (out[-1][0] + tok, out[-1][1])
    return [(w, t) for w, t in out if w]


def align(audio: Path, text: str) -> list[Word]:
    """Times every script word by matching the script against what is heard, so captions land exactly on the voice."""
    toks = list(re.finditer(r"\S+", text))
    norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
    heard, total = _heard(audio), duration(audio)
    starts: list[float | None] = [None] * len(toks)
    match = difflib.SequenceMatcher(None, [norm(m.group()) for m in toks], [norm(w) for w, _ in heard], autojunk=False)
    hits = 0
    for a, b, n in match.get_matching_blocks():
        for k in range(n):
            starts[a + k], hits = heard[b + k][1], hits + 1
    if hits < 0.6 * len(toks):
        raise RuntimeError(f"only {hits} of {len(toks)} words recognized")
    # spread unrecognized words (names, numbers) between their neighbours by length
    known = [(-1, 0.1)] + [(i, t) for i, t in enumerate(starts) if t is not None] + [(len(toks), total - 0.15)]
    for (i, ti), (j, tj) in zip(known, known[1:]):
        inner = range(max(i, 0), j)
        weights = [len(toks[k].group()) + 2 for k in inner]
        t = ti
        for k, w in zip(inner, weights):
            if starts[k] is None:
                starts[k] = t
            t += (tj - ti) * w / sum(weights)
    words = []
    for k, m in enumerate(toks):
        end = starts[k + 1] if k + 1 < len(toks) else total
        words.append(Word(m.group(), starts[k], max(starts[k] + 0.08, min(end, starts[k] + 0.9)), m.start()))
    return words


def master(src: Path, out_mp3: Path, max_seconds: float | None = None) -> None:
    """Cleans the voice up like a finished video: less rumble, more presence, even level at YouTube loudness.
    Speeds up slightly (12% at most) when the read is longer than max_seconds."""
    tempo = min(1.12, duration(src) / max_seconds) if max_seconds else 1.0
    chain = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.12,"
             "highpass=f=75,equalizer=f=220:t=q:w=1:g=-1.5,equalizer=f=3800:t=q:w=1.1:g=2.5,treble=g=1.5:f=9000,"
             "acompressor=threshold=-20dB:ratio=3:attack=6:release=90:makeup=2,")
    if tempo > 1.01:
        chain += f"atempo={tempo:.3f},"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-af", chain + "loudnorm=I=-14:TP=-1.2:LRA=7",
                    "-ar", "48000", "-b:a", "192k", str(out_mp3)], check=True)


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
               kokoro_speed: float = 1.0, gemini_voice: str = "", max_seconds: float | None = None) -> list[Word]:
    """ElevenLabs when a key and voice id are set, then a Gemini voice if the niche names one, otherwise the free Kokoro voice."""
    raw = out_mp3.with_suffix(".raw.wav")
    words = None
    if env("VOICE") == "silent":
        words = placeholder(text, out_mp3)
    elif env("ELEVENLABS_API_KEY") and voice_id and voice_id != "CHANGE_ME":
        words = elevenlabs(text, voice_id, out_mp3)
    elif gemini_voice and env("GEMINI_API_KEY"):
        try:
            gemini(text, gemini_voice, raw)
            master(raw, out_mp3, max_seconds)
            words = align(out_mp3, text)
        except Exception as exc:
            print(f"[voice] {exc}; using Kokoro for this one")
            words = None
    if words is None:
        try:
            words = kokoro(text, kokoro_voice, out_mp3, kokoro_speed)
            try:
                master(out_mp3.with_suffix(".wav"), out_mp3, max_seconds)
                words = align(out_mp3, text)
            except Exception as exc:  # the estimated timings still fit the unmastered file
                print(f"[voice] word timing failed ({exc}), using estimates")
                words = kokoro(text, kokoro_voice, out_mp3, kokoro_speed)
        except Exception as exc:
            print(f"[voice] Kokoro failed ({exc}), using a silent placeholder track")
            words = placeholder(text, out_mp3)
    out_mp3.with_suffix(".words.json").write_text(json.dumps([w.__dict__ for w in words]))
    return words


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())
