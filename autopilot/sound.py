"""Sound effects and a light music bed, synthesized here so there is no licence to worry about.

Effects follow the render spec's events, so a building lands with a thump at the moment it lands on screen (timings from render3d/world.js)."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import soundfile

SR = 48000
CUT_VOLUME = 0.05
MUSIC_VOLUME = 0.075  # the voice peaks near 1.0, so this sits well under it
BEAT = 60 / 104
CHORDS = {  # semitones from the key note, one chord a bar
    "bright": [(0, 4, 7), (7, 11, 14), (9, 12, 16), (5, 9, 12)],
    "tense": [(0, 3, 7), (8, 12, 15), (5, 8, 12), (7, 11, 14)],
}


def _t(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * SR)) / SR


def _tone(freq, seconds: float, decay: float, partials=((1, 1.0),)) -> np.ndarray:
    """A plucked tone. freq is a number, or an array for a slide."""
    t = _t(seconds)
    phase = 2 * np.pi * np.cumsum(np.broadcast_to(freq, t.shape)) / SR
    out = sum(a * np.sin(n * phase) * np.exp(-t * decay * n ** 0.5) for n, a in partials)
    return out * np.minimum(1, t / 0.004) * np.minimum(1, (seconds - t) / 0.01)


def _noise(rng, seconds: float, low: float, high: float) -> np.ndarray:
    n = int(seconds * SR)
    spectrum, f = np.fft.rfft(rng.standard_normal(n)), np.fft.rfftfreq(n, 1 / SR)
    spectrum[(f < low) | (f > high)] = 0
    out = np.fft.irfft(spectrum, n)
    return out / (np.abs(out).max() + 1e-9)


def _swell(seconds: float, peak: float) -> np.ndarray:
    """Rises to 1 at `peak` (0 to 1 of the length) and falls back to 0."""
    u = np.linspace(0, 1, int(seconds * SR))
    return np.where(u < peak, u / peak, (1 - u) / (1 - peak)) ** 2


def _hz(semitones: float) -> float:
    return 261.63 * 2 ** (semitones / 12)


BELL = ((1, 1.0), (2.76, 0.4), (5.4, 0.15))
MARIMBA = ((1, 1.0), (3.9, 0.25))


def _whoosh(rng, seconds=0.45):
    return _noise(rng, seconds, 300, 2600) * _swell(seconds, 0.6)


def _thump(rng):
    t = _t(0.45)
    return _tone(50 + 90 * np.exp(-t * 22), 0.45, 9) + 0.25 * _noise(rng, 0.45, 100, 900) * np.exp(-t * 28)


def _caw(rng, pitch=1.0):
    t = _t(0.3)
    f = pitch * (620 - 230 * t / 0.3) * (1 + 0.05 * np.sin(2 * np.pi * 47 * t))
    return (_tone(f, 0.3, 3, ((1, .6), (2, .8), (3, .7), (4, .4))) * 0.4 + 0.25 * _noise(rng, 0.3, 900, 3200) * np.exp(-t * 6)) * np.sin(np.pi * t / 0.3) ** 0.5


def _boom(rng, seconds=1.3):
    t = _t(seconds)
    return _noise(rng, seconds, 30, 260) * np.exp(-t * 4) + 0.3 * _noise(rng, seconds, 1500, 7000) * np.exp(-t * 7) * (rng.random(t.size) > 0.6)


def _run(notes, gap=0.07, partials=BELL, seconds=0.7, decay=7):
    """Notes one after another, as (offset, sound) pairs."""
    return [(k * gap, 0.6 * _tone(_hz(n), seconds, decay, partials)) for k, n in enumerate(notes)]


def _effect(event: dict, rng) -> list[tuple[float, np.ndarray]]:
    """(seconds after the event, sound) for one event of the render spec, loudest around 1."""
    kind = event["type"]
    if kind == "build":  # it assembles for 1.2 s, then lands
        return [(0.15 + 0.17 * k, 0.45 * _tone(_hz(n), 0.18, 18, MARIMBA)) for k, n in enumerate((0, 2, 4, 7, 9, 12))] + [(1.2, 1.1 * _thump(rng))] + \
               [(1.27 + a, 0.5 * s) for a, s in _run((12, 16, 19, 24))]
    if kind == "coins" and event.get("lost"):  # slipping away, note by note
        return [(0.22 * k, 0.45 * _tone(_hz(n), 0.6, 6, BELL)) for k, n in enumerate((31, 28, 26, 23, 19))]
    if kind == "coins":
        return [(a + 0.08 * k, 0.55 * _tone(_hz(n), 0.4, 11, BELL)) for k, (a, n) in enumerate(((0, 23), (0, 28), (0.1, 23), (0.1, 28), (0.15, 31)))]
    if kind == "remove":
        t = _t(0.5)
        return [(0, 0.7 * _tone(900 * np.exp(-t * 4), 0.5, 4)), (0.25, 0.5 * _whoosh(rng, 0.4))]
    if kind == "crow_flyby":
        return [(a, 0.6 * _caw(rng, p)) for a, p in ((0.2, 1), (0.6, 1.15), (1.5, 0.92), (1.85, 1.05), (2.7, 1.1))] + [(0.4, 0.4 * _whoosh(rng, 1.0))]
    if kind == "attack":  # three dives, each ends in a hit
        return [(h - 0.5, 0.7 * _caw(rng, 1 + 0.1 * k)) for k, h in enumerate((0.9, 1.7, 2.5))] + [(h, 1.1 * _thump(rng)) for h in (0.9, 1.7, 2.5)] + \
               [(h, 0.6 * _boom(rng, 0.8)) for h in (0.9, 1.7, 2.5)]
    if kind == "storm":
        seconds = event.get("dur", 6)
        fade = np.minimum(1, np.minimum(_t(seconds), seconds - _t(seconds)) / 0.6)
        return [(0, 0.16 * _noise(rng, seconds, 900, 7000) * fade), (0.3, 0.9 * _boom(rng, 1.8))]
    if kind == "crumble":
        return [(0, 0.9 * _boom(rng, 1.6))] + [(0.3 + 0.25 * k, 0.5 * _thump(rng)) for k in range(3)]
    if kind == "fireworks":
        return [(0.45 * k, 0.55 * _boom(rng)) for k in range(4)] + [(0.2 + a, 0.5 * s) for a, s in _run((12, 16, 19, 24, 28))]
    if kind == "shield":
        t = _t(1.0)
        return [(0, 0.5 * _tone(_hz(0) * (1 + t), 1.0, 1.5, BELL))] + [(0.5 + a, 0.6 * s) for a, s in _run((12, 19, 24, 31), 0.09, seconds=1.0, decay=4)]
    if kind == "fire":  # charges for 0.4 s, then shoots
        t = _t(0.4)
        rise = 0.45 * _tone(240 * np.exp(t * 3.6), 0.4, 0.5, ((1, .8), (2, .3)))
        if event.get("style") == "beam":
            z = _t(0.9)
            zap = _tone(980 * np.exp(-z * 1.3) * (1 + 0.08 * np.sin(2 * np.pi * 38 * z)), 0.9, 1.6, ((1, .7), (2, .45), (3, .3)))
            return [(0, rise), (0.4, 0.8 * zap), (0.42, 0.5 * _boom(rng, 0.7))]
        return [(0, rise), (0.4, 1.1 * _thump(rng)), (0.4, 0.8 * _boom(rng, 0.9)), (0.72, 0.5 * _boom(rng, 0.6))]
    if kind == "visitor":
        horn = _tone(_hz(-8), 0.5, 2, ((1, .7), (2, .5), (3, .3)))
        return [(0.2, 0.5 * horn), (0.75, 0.5 * horn)]
    if kind in ("cheer", "join"):
        return _run((7, 12, 16, 19), 0.08, MARIMBA, 0.4, 9)
    return []


def _music(seconds: float, day: int, tense: bool) -> np.ndarray:
    """A soft marimba loop with a round bass. The key and the pattern change with the day."""
    out, key = np.zeros(int(seconds * SR) + SR), (0, 2, -3, 5, -1)[day % 5]
    pattern = [(0, 1, 2, 1, 0, 2, 1, 2), (0, 2, 1, 2, 0, 2, 1, 0), (2, 1, 0, 1, 2, 0, 1, 2)][day % 3]
    chords = CHORDS["tense" if tense else "bright"]
    for step in range(math.ceil(seconds / (BEAT / 2))):
        bar, at = divmod(step, 8)
        chord = chords[bar % len(chords)]
        notes = [(chord[pattern[at]] + key, 0.8 if at % 4 == 0 else 0.55, 0.45, 8, MARIMBA)]
        if at in (0, 3, 4):
            notes.append((chord[0] + key - 24, 0.9, 0.5, 5, ((1, 1.0), (2, 0.25))))
        start = int(step * BEAT / 2 * SR)
        for note, volume, length, decay, partials in notes:
            s = volume * _tone(_hz(note), length, decay, partials)
            end = min(out.size, start + s.size)
            out[start:end] += s[:end - start]
    return out[:int(seconds * SR)]


def bed(spec: dict, day: int, out_wav: Path, music: bool = True) -> Path:
    """Everything except the voice, for one render spec."""
    total, rng = spec["duration"], np.random.default_rng(day)
    mix = np.zeros(int(total * SR) + 1)

    def add(at: float, sound: np.ndarray, volume: float) -> None:
        start = int(at * SR)
        if start < 0:  # the opening event is already under way
            sound, start = sound[-start:], 0
        sound = sound[:max(0, mix.size - start)]
        mix[start:start + sound.size] += volume * sound

    if music:
        tense = spec["world"].get("time_of_day") in ("night", "storm") or any(e["type"] == "attack" for e in spec["events"])
        track = _music(total, day, tense)
        add(0, track * np.minimum(1, np.linspace(total, 0, track.size) / 1.5), MUSIC_VOLUME)
    for shot in spec["shots"][1:]:
        add(shot["start"] - 0.2, _whoosh(rng, 0.35), CUT_VOLUME)
    for event in spec["events"]:
        for at, sound in _effect(event, rng):
            add(event["t"] + at, sound, 0.3)
    soundfile.write(out_wav, np.clip(mix, -1, 1).astype(np.float32), SR, subtype="PCM_16")
    return out_wav
