"""Speaks an episode's lines and times them: python why/voice.py <episode dir>/<name>

Reads name.json ({"lines": [[key, text, pause after], ...]}), writes name.wav and adds "times" and "words" to the json.
Kokoro is free and runs here, so an episode costs nothing and needs no key."""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from autopilot.voice import KOKORO_FILES, _kokoro_dir  # noqa: E402

LEAD = 0.12


def words(text: str, start: float, seconds: float) -> list:
    """Spreads the words over the line, longer ones and the ends of sentences for longer."""
    parts = text.split()
    weight = [len(w) + 2 + (3 if w[-1] in ".,?!" else 0) for w in parts]
    out, at = [], start
    for word, w in zip(parts, weight):
        step = seconds * w / sum(weight)
        out.append([word, round(at, 3), round(at + step, 3)])
        at += step
    return out


def speak(base: Path) -> None:
    from kokoro_onnx import Kokoro
    d = _kokoro_dir()
    kokoro = Kokoro(str(d / KOKORO_FILES[0]), str(d / KOKORO_FILES[1]))
    ep = json.loads(base.with_suffix(".json").read_text())
    audio, ep["times"], ep["words"], at, rate = [], [], [], LEAD, 24000
    audio.append(np.zeros(int(LEAD * rate), "f"))
    for key, text, pause in ep["lines"]:
        a, rate = kokoro.create(text, voice=ep.get("voice", "am_fenrir"), speed=1.0, lang="en-us")
        loud = np.where(np.abs(a) > 0.012)[0]
        a = a[max(0, loud[0] - 300):loud[-1] + 900].astype("f")
        seconds = len(a) / rate
        ep["times"].append([key, round(at, 3), round(at + seconds, 3)])
        ep["words"] += words(text, at, seconds)
        audio += [a, np.zeros(int(pause * rate), "f")]
        at += seconds + pause
    ep["total"] = round(at, 2)
    sf.write(base.with_suffix(".wav"), np.concatenate(audio), rate)
    base.with_suffix(".json").write_text(json.dumps(ep))


if __name__ == "__main__":
    speak(Path(sys.argv[1]))
