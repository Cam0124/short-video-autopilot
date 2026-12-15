"""Builds one 1080x1920 silent clip per scene: AI clip, stock footage, or animated card."""
from __future__ import annotations

import base64
import random
import subprocess
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import images
from .config import Niche, env

W, H, FPS = 1080, 1920, 30
FONT_BOLD = "/usr/share/fonts/opentype/inter/Inter-Black.otf"
FONT_FALLBACK = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _font(size: int) -> ImageFont.FreeTypeFont:
    for f in (env("CARD_FONT"), FONT_BOLD, FONT_FALLBACK):
        if f and Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size)


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _run(cmd: list[str]) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *cmd], check=True)


# ---------- cards ----------

def _wrap(d, text: str, font, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and d.textlength(trial, font=font) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + ([cur] if cur else [])


def render_card(niche: Niche, headline: str, index: int, out_png: Path) -> None:
    top, bottom = _hex(niche.background[0]), _hex(niche.background[1])
    img = Image.new("RGB", (W, H), top)
    px = ImageDraw.Draw(img)
    for y in range(H):  # vertical gradient, drawn once per card
        t = y / H
        px.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    # soft accent glow, drawn at quarter size then scaled up
    glow = Image.new("RGB", (W // 4, H // 4), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    rnd = random.Random(index)
    cx, cy = rnd.randint(40, W // 4 - 40), rnd.randint(60, H // 4 - 60)
    gd.ellipse([cx - 90, cy - 90, cx + 90, cy + 90], fill=_hex(niche.accent_color))
    glow = glow.filter(ImageFilter.GaussianBlur(40)).resize((W, H))
    img = Image.blend(img, Image.composite(glow, img, glow.convert("L")), 0.35)

    d = ImageDraw.Draw(img)
    text = headline.strip()
    size = 150 if len(text) < 18 else 120 if len(text) < 34 else 96
    font = _font(size)
    lines = _wrap(d, text.upper(), font, W - 160) if text else []
    line_h = int(size * 1.12)
    y = int(H * 0.40) - (len(lines) * line_h) // 2
    accent = _hex(niche.accent_color)
    for line in lines:
        w = d.textlength(line, font=font)
        d.text(((W - w) / 2, y), line, font=font, fill=(255, 255, 255), stroke_width=6, stroke_fill=(0, 0, 0))
        y += line_h
    if lines:
        d.rounded_rectangle([(W / 2 - 120, y + 30), (W / 2 + 120, y + 46)], radius=8, fill=accent)
    small = _font(44)
    label = niche.name.upper()
    d.text(((W - d.textlength(label, font=small)) / 2, H - 260), label, font=small, fill=(255, 255, 255, 160))
    img.save(out_png)


def still_clip(png: Path, seconds: float, out_mp4: Path, index: int = 0) -> None:
    """Slow push-in or drift over a still, alternating direction per scene."""
    frames = max(1, int(seconds * FPS))
    step = 0.12 / frames
    moves = [
        ("iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
        ("(iw-iw/zoom)*on/{f}", "ih/2-(ih/zoom/2)"),
        ("iw/2-(iw/zoom/2)", "(ih-ih/zoom)*on/{f}"),
        ("(iw-iw/zoom)*(1-on/{f})", "ih/2-(ih/zoom/2)"),
    ]
    x, y = (m.format(f=frames) for m in moves[index % len(moves)])
    _run([
        "-loop", "1", "-i", str(png), "-t", f"{seconds:.3f}",
        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},scale={W*2}:{H*2},"
               f"zoompan=z='1.04+{step:.6f}*on':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS},format=yuv420p",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out_mp4),
    ])


def card_clip(niche: Niche, headline: str, index: int, seconds: float, out_mp4: Path) -> None:
    png = out_mp4.with_suffix(".png")
    render_card(niche, headline, index, png)
    still_clip(png, seconds, out_mp4, 0)


# ---------- stock footage ----------

def pexels_video(query: str, out_raw: Path) -> bool:
    key = env("PEXELS_API_KEY")
    if not key:
        return False
    try:
        r = requests.get(
            "https://api.pexels.com/videos/search",
            headers={"Authorization": key},
            params={"query": query, "orientation": "portrait", "size": "medium", "per_page": 10},
            timeout=30,
        )
        r.raise_for_status()
        videos = r.json().get("videos", [])
        random.shuffle(videos)
        for v in videos:
            files = [f for f in v.get("video_files", []) if f.get("height", 0) >= 1280 and f.get("height", 0) > f.get("width", 0)]
            if not files:
                continue
            best = min(files, key=lambda f: abs(f["height"] - 1920))
            data = requests.get(best["link"], timeout=120)
            data.raise_for_status()
            out_raw.write_bytes(data.content)
            return True
    except Exception as exc:
        print(f"[visuals] pexels failed for '{query}': {exc}")
    return False


# ---------- AI clips (Gemini Omni Flash) ----------

def ai_clip(prompt: str, out_raw: Path) -> bool:
    key = env("GEMINI_API_KEY")
    if not key or env("DISABLE_AI_CLIPS") == "1":
        return False
    try:
        r = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={
                "model": env("VIDEO_MODEL", "gemini-omni-1.1-flash"),
                "input": prompt + " Vertical 9:16 framing, cinematic, no on-screen text, no people's faces.",
                "response_format": {"type": "video", "aspect_ratio": "9:16", "resolution": env("VIDEO_RESOLUTION", "720p")},
            },
            timeout=900,
        )
        r.raise_for_status()
        for step in r.json().get("steps", []):
            for part in step.get("content", []):
                if part.get("type") == "video" and part.get("data"):
                    out_raw.write_bytes(base64.b64decode(part["data"]))
                    return True
        print("[visuals] AI clip response had no video")
    except Exception as exc:
        print(f"[visuals] AI clip failed: {exc}")
    return False


def fit_clip(raw: Path, seconds: float, out_mp4: Path) -> None:
    """Crop/scale any footage to 1080x1920, loop if short, trim to the scene length."""
    _run([
        "-stream_loop", "-1", "-i", str(raw), "-t", f"{seconds:.3f}",
        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
               f"eq=contrast=1.05:saturation=1.1,format=yuv420p",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out_mp4),
    ])


def build_scene(niche: Niche, scene, index: int, seconds: float, workdir: Path) -> tuple[Path, str]:
    """Returns the clip and what it ended up as ("footage" or "card")."""
    out = workdir / f"scene_{index:02d}.mp4"
    raw = workdir / f"scene_{index:02d}_raw.mp4"
    ok = False
    if scene.visual == "ai_clip":
        ok = ai_clip(scene.visual_prompt, raw) or pexels_video(scene.visual_prompt[:60], raw)
    elif scene.visual == "stock":
        ok = pexels_video(scene.visual_prompt, raw)
    elif scene.visual == "image":
        png = workdir / f"scene_{index:02d}.png"
        prompt = f"{scene.visual_prompt}. {niche.visual_style}. Vertical 9:16 composition, no text or letters."
        images.generate(prompt, png)
        still_clip(png, seconds, out, index)
        return out, "footage"
    if ok:
        fit_clip(raw, seconds, out)
        return out, "footage"
    headline = scene.on_screen_text or " ".join(scene.narration.split()[:6])
    card_clip(niche, headline, index, seconds, out)
    return out, "card"
