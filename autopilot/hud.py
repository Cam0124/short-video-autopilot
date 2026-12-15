"""Game-style on-screen layer: one-word pop captions, a stats bar, pop badges and
top-comment cards, like the reference channels."""
from __future__ import annotations

import re
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .config import ROOT

W, H = 1080, 1920
FONTS = ROOT / "assets" / "fonts"
DISPLAY = FONTS / "LuckiestGuy-Regular.ttf"
ROUND = FONTS / "LilitaOne-Regular.ttf"
POP_COLORS = ["#FFE14D", "#FF4D6D", "#4DFF88", "#4DD2FF", "#FF9F1C"]


def _font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def _ass(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def _ts(t: float) -> str:
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def _clean(s: str) -> str:
    return s.replace("\\", "").replace("{", "(").replace("}", ")")


ASS_STYLES = [
    # one-word captions: huge, thick outline, soft shadow, centered a little below middle
    "Style: Word,Luckiest Guy,150,&H00FFFFFF,&H00FFFFFF,&H00101010,&H96000000,0,0,0,0,100,100,2,0,1,11,5,5,60,60,0,1",
    "Style: Pop,Luckiest Guy,92,&H00FFFFFF,&H00FFFFFF,&H00101010,&H00000000,0,0,0,0,100,100,1,0,3,22,0,5,60,60,0,1",
    "Style: Choice,Luckiest Guy,100,&H00FFFFFF,&H00FFFFFF,&H00101010,&HC8000000,0,0,0,0,100,100,1,0,3,28,0,5,60,60,0,1",
]


def word_events(words, emphasis_every: int = 5) -> list[str]:
    """One word on screen at a time, popping in. Numbers, money and shouted words get color."""
    events = []
    for i, w in enumerate(words):
        end = words[i + 1].start if i + 1 < len(words) else w.end + 0.5
        text = _clean(w.text.upper().strip(",;:\"'"))
        if not text:
            continue
        hot = bool(re.search(r"\d|\$|!", w.text)) or len(text) >= 7 or i % emphasis_every == 0
        color = _ass(POP_COLORS[i % len(POP_COLORS)]) if hot else "&H00FFFFFF"
        events.append(
            f"Dialogue: 5,{_ts(w.start)},{_ts(max(end, w.start + 0.12))},Word,,0,0,0,,"
            f"{{\\an5\\pos(540,1180)\\c{color}\\fscx125\\fscy125\\t(0,90,\\fscx100\\fscy100)}}{text}"
        )
    return events


def pop_events(pops: list[tuple[float, str]]) -> list[str]:
    """'+40 COINS', 'KA-CHING!' badges that bounce in at an angle."""
    out = []
    for k, (t, text) in enumerate(pops):
        color = _ass(["#2BD576", "#FF4D6D", "#FFB020", "#4DA3FF"][k % 4])
        angle = -8 if k % 2 == 0 else 7
        out.append(
            f"Dialogue: 6,{_ts(t)},{_ts(t + 1.6)},Pop,,0,0,0,,"
            f"{{\\an5\\pos(540,820)\\frz{angle}\\3c{color}\\fscx40\\fscy40\\t(0,120,\\fscx115\\fscy115)\\t(120,220,\\fscx100\\fscy100)\\fad(0,200)}}"
            f"{_clean(text.upper())}"
        )
    return out


def choice_events(a: str, b: str, start: float, end: float, accent: str) -> list[str]:
    acc = _ass(accent)
    return [
        f"Dialogue: 7,{_ts(start)},{_ts(end)},Choice,,0,0,0,,{{\\an5\\pos(540,760)\\fscx60\\fscy60\\t(0,150,\\fscx100\\fscy100)}}{{\\c{acc}}}A{{\\c&H00FFFFFF&}}  {_clean(a.upper())}",
        f"Dialogue: 7,{_ts(start + 0.35)},{_ts(end)},Choice,,0,0,0,,{{\\an5\\pos(540,960)\\fscx60\\fscy60\\t(0,150,\\fscx100\\fscy100)}}{{\\c{acc}}}B{{\\c&H00FFFFFF&}}  {_clean(b.upper())}",
    ]


# ---------------- PNG overlays ----------------

def _pill(d: ImageDraw.ImageDraw, box, label: str, value: str, accent: str) -> None:
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, radius=22, fill=(255, 255, 255, 240), outline=accent, width=6)
    d.text((x0 + 26, y0 + 14), label.upper(), font=_font(ROUND, 30), fill=(120, 120, 130))
    d.text((x0 + 26, y0 + 44), value, font=_font(DISPLAY, 58), fill=(20, 20, 28))


def stats_bar(stats: list[tuple[str, str]], progress: tuple[str, float] | None, accent: str, out_png: Path) -> None:
    """Up to 4 stat pills in a 2x2 grid plus an optional progress bar, at the top of the frame."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad, gap, pw, ph = 40, 20, (W - 80 - 20) // 2, 120
    for i, (label, value) in enumerate(stats[:4]):
        col, row = i % 2, i // 2
        x, y = pad + col * (pw + gap), 210 + row * (ph + gap)
        _pill(d, (x, y, x + pw, y + ph), label, value, accent)
    if progress:
        label, pct = progress
        y = 210 + ((min(len(stats), 4) + 1) // 2) * (ph + gap)
        d.rounded_rectangle((pad, y, W - pad, y + 70), radius=35, fill=(255, 255, 255, 235), outline=accent, width=6)
        d.text((pad + 28, y + 14), label.upper(), font=_font(ROUND, 38), fill=(30, 30, 40))
        bx0, bx1 = W // 2 - 20, W - pad - 24
        d.rounded_rectangle((bx0, y + 20, bx1, y + 50), radius=15, fill=(225, 225, 232))
        fill_to = bx0 + int((bx1 - bx0) * max(0.03, min(1.0, pct / 100)))
        d.rounded_rectangle((bx0, y + 20, fill_to, y + 50), radius=15, fill=accent)
    img.save(out_png)


def comment_card(platform: str, username: str, text: str, likes: int, out_png: Path) -> None:
    """A top-comment card like the reference channels show when a comment wins."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    body = _font(ROUND, 50)
    lines = textwrap.wrap(text.strip(), width=30)[:4]
    x0, x1 = 70, W - 70
    y0 = 640
    y1 = y0 + 150 + 62 * len(lines)
    d.rounded_rectangle((x0 + 10, y0 + 14, x1 + 10, y1 + 14), radius=34, fill=(0, 0, 0, 120))
    d.rounded_rectangle((x0, y0, x1, y1), radius=34, fill=(255, 255, 255, 255), outline=(30, 30, 30), width=5)
    badge_color = {"youtube": (255, 40, 40), "instagram": (225, 48, 108), "tiktok": (20, 20, 20)}.get(platform, (80, 80, 255))
    tag = f" TOP COMMENT · {platform.upper()} "
    tf = _font(DISPLAY, 34)
    tw = d.textlength(tag, font=tf)
    d.rounded_rectangle((x0 + 30, y0 - 26, x0 + 30 + tw + 10, y0 + 28), radius=14, fill=badge_color)
    d.text((x0 + 35, y0 - 20), tag, font=tf, fill=(255, 255, 255))
    d.text((x0 + 40, y0 + 50), f"@{username}"[:28], font=_font(ROUND, 40), fill=(130, 130, 140))
    y = y0 + 104
    for line in lines:
        d.text((x0 + 40, y), line, font=body, fill=(15, 15, 20))
        y += 62
    heart = _font(DISPLAY, 46)
    d.text((x1 - 150, y0 + 46), "♥", font=_font(ROUND, 52), fill=(255, 40, 80))
    d.text((x1 - 100, y0 + 52), _short(likes), font=heart, fill=(60, 60, 70))
    img.save(out_png)


def _short(n: int) -> str:
    return f"{n/1000:.1f}K" if n >= 1000 else str(n)
