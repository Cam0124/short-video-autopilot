"""Turns frames into the finished Short: python why/film.py <frames dir> <episode dir>/<name> <out.mp4>

Adds the voice, word captions, music, and whatever the episode's own <name>_film.py brings: sounds(add, k) and cards(card, t, k),
where k knows the times (k.start, k.end, k.word)."""
import glob
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from autopilot import sound as S  # noqa: E402

SR, SIZE = 48000, (1080, 1920)
YELLOW, INK = "#FFE14D", "#17110f"


class Kit:
    """Times and home-made sounds for an episode."""

    def __init__(self, ep: dict):
        self.ep, self.S, self.rng, self.sr = ep, S, np.random.default_rng(4), SR
        self.fps = ep.get("fps", 24)
        self.frames = int(ep["total"] * self.fps)
        self.seconds = self.frames / self.fps
        keys = [k for k, _, _ in ep["times"]]
        shift = ep.get("shift", {})   # a shot can start later than its line
        self.start = {k: max(0, a - 0.1 + shift.get(k, 0)) for k, a, _ in ep["times"]}
        self.start[keys[0]] = 0
        self.end = {k: self.start[keys[i + 1]] if i + 1 < len(keys) else self.seconds for i, k in enumerate(keys)}

    def word(self, text: str, nth: int = 0) -> float:
        """When the nth `text` is said."""
        return [a for w, a, _ in self.ep["words"] if w.strip(".,?!:").lower() == text][nth]

    def quack(self, pitch=1.0, seconds=0.2):
        t = S._t(seconds)
        phase = 2 * np.pi * np.cumsum(pitch * (430 - 150 * t / seconds) * (1 + 0.03 * np.sin(2 * np.pi * 60 * t))) / SR
        tone = np.tanh(4 * np.sin(phase)) * 0.5 + 0.3 * np.sin(3 * phase) + 0.25 * np.sin(5 * phase)
        return tone * np.minimum(1, t / 0.012) * np.exp(-t * 7) * np.minimum(1, (seconds - t) / 0.03)

    def flap(self):
        return S._noise(self.rng, 0.13, 200, 1500) * S._swell(0.13, 0.4)

    def splat(self):
        n = self.rng.uniform(0.10, 0.18)
        t = S._t(n)
        return S._noise(self.rng, n, 250, 2600) * np.exp(-t * 30) + 0.6 * S._tone(190 * np.exp(-t * 14), n, 16)

    def slide(self, a, b, seconds):
        return S._tone(a * (b / a) ** (S._t(seconds) / seconds), seconds, 0.6)

    def ding(self, note=24):
        return S._tone(S._hz(note), 0.9, 5, S.BELL)

    def whoosh(self, seconds=0.35):
        return S._whoosh(self.rng, seconds)

    def thump(self):
        return S._thump(self.rng)

    def boom(self, seconds=1.3):
        return S._boom(self.rng, seconds)


def soundtrack(k: Kit, episode, voice: Path, out: Path) -> None:
    mix = np.zeros(int(k.seconds * SR))

    def add(at, sound, volume):
        a = int(max(0, at) * SR)
        sound = sound[:max(0, mix.size - a)]
        mix[a:a + sound.size] += sound * volume

    for key in list(k.start)[1:]:
        add(k.start[key] - 0.2, k.whoosh(), 0.22)
    episode.sounds(add, k)
    music = S._music(k.seconds, k.ep.get("tune", 2), False)[:mix.size]
    t = np.arange(music.size) / SR
    gain = np.ones(music.size)
    for a, b in getattr(episode, "silences", lambda k: [])(k):
        gain[(t > a) & (t < b)] = 0
    gain = np.convolve(gain, np.ones(2400) / 2400, "same")
    mix[:music.size] += music * 0.08 * gain * np.minimum(1, (k.seconds - t) / 0.6)
    v, rate = sf.read(voice)
    v = np.interp(np.arange(int(len(v) / rate * SR)) / SR, np.arange(len(v)) / rate, v)[:mix.size]
    mix[:v.size] += v / np.abs(v).max() * 0.85
    sf.write(out, np.tanh(mix * 1.05) * 0.92, SR)


fonts: dict = {}


def text(d, xy, words, size, fill, edge):
    wide = ImageFont.truetype(str(ROOT / "assets/fonts/LilitaOne-Regular.ttf"), 100).getlength(words) / 100 * size + 2 * edge
    size = int(min(1, 1030 / max(1, wide)) * size)   # a long word stays inside the picture
    font = fonts.setdefault(size, ImageFont.truetype(str(ROOT / "assets/fonts/LilitaOne-Regular.ttf"), size))
    d.text((xy[0], xy[1] + edge * 0.5), words, font=font, fill=(0, 0, 0, 110), anchor="mm", stroke_width=edge, stroke_fill=(0, 0, 0, 110))
    d.text(xy, words, font=font, fill=fill, anchor="mm", stroke_width=edge, stroke_fill=INK)


def episode_code(base: Path):
    spec = importlib.util.spec_from_file_location("episode_film", base.with_name(base.name + "_film.py"))
    episode = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(episode)
    return episode


def new_sound(video: Path, base: Path, out: Path) -> None:
    """Gives a finished video a new soundtrack and leaves its pictures alone."""
    k, wav = Kit(json.loads(base.with_suffix(".json").read_text())), out.with_suffix(".wav")
    soundtrack(k, episode_code(base), base.with_suffix(".wav"), wav)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)], check=True)
    wav.unlink()


def film(frames: Path, base: Path, out: Path) -> None:
    ep = json.loads(base.with_suffix(".json").read_text())
    episode = episode_code(base)
    k, wav = Kit(ep), out.with_suffix(".wav")
    files = sorted(glob.glob(f"{frames}/*.jpg"))
    if len(files) != k.frames:
        sys.exit(f"{len(files)} of {k.frames} frames are here")
    soundtrack(k, episode, base.with_suffix(".wav"), wav)
    strong, words = {w.upper() for w in ep.get("strong", [])}, ep["words"]
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", str(k.fps), "-i", "-", "-i", str(wav),
                            "-t", str(k.seconds), "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                            "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    for f in range(k.frames):
        t, im = f / k.fps, Image.open(files[f]).convert("RGB").resize(SIZE, Image.LANCZOS)
        d = ImageDraw.Draw(im, "RGBA")
        said = [i for i, w in enumerate(words) if w[1] <= t + 0.02]
        y = episode.caption_height(t, k) if hasattr(episode, "caption_height") else 1500
        if said and y:
            word, a, b = words[said[-1]]
            until = min(words[said[-1] + 1][1] if said[-1] + 1 < len(words) else 1e9, b + 0.3)
            if t < until:
                word = word.strip(".,?!:").upper()
                text(d, (540, y), word, int(140 * (1 + 0.2 * max(0, 1 - (t - a) / 0.1))), YELLOW if word in strong else "white", 12)

        def card(a, b, big, small, y=175, size=150, x=540, color=YELLOW):
            """A number that pops in at a and stays until b."""
            if a <= t < b:
                pop = 0.6 + 0.4 * min(1, (t - a) / 0.09) + 0.14 * max(0, 1 - abs(t - a - 0.12) / 0.07)
                text(d, (x, y), big, int(size * pop), color, 13)
                text(d, (x, y + size * 0.78), small, int(size * 0.46 * pop), "white", 10)

        episode.cards(card, t, k)
        enc.stdin.write(im.tobytes())
    enc.stdin.close()
    if enc.wait():
        sys.exit("ffmpeg failed")
    wav.unlink()


if __name__ == "__main__":
    if sys.argv[1] == "--sound":
        new_sound(*map(Path, sys.argv[2:5]))
    else:
        film(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
