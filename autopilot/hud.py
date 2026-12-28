"""Game-style on-screen layer: one-word pop captions, a stats bar, pop badges and
top-comment cards, like the reference channels."""
from __future__ import annotations

import math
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
    # one-word captions: huge, thick outline, soft shadow, in the lower third so they don't cover the action
    "Style: Word,Luckiest Guy,138,&H00FFFFFF,&H00FFFFFF,&H002B1608,&H8C000000,0,0,0,0,100,100,2,0,1,12,6,5,60,60,0,1",
    "Style: Pop,Luckiest Guy,84,&H00FFFFFF,&H00FFFFFF,&H00101010,&H00000000,0,0,0,0,100,100,1,0,3,22,0,5,60,60,0,1",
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
            f"{{\\an5\\pos(540,1345)\\c{color}\\fscx125\\fscy125\\t(0,90,\\fscx100\\fscy100)}}{text}"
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
            f"{{\\an5\\pos(540,455)\\frz{angle}\\3c{color}\\fscx40\\fscy40\\t(0,120,\\fscx115\\fscy115)\\t(120,220,\\fscx100\\fscy100)\\fad(0,200)}}"
            f"{_clean(text.upper())}"
        )
    return out


# ---------------- PNG overlays ----------------

SS = 3  # draw at 3x and shrink, for smooth edges


def _icon(d: ImageDraw.ImageDraw, kind: str, x: float, y: float, s: float) -> None:
    """Small game icons drawn in a box of size s: sun, coin, person, house."""
    if kind == "day":
        d.ellipse((x + s * .25, y + s * .25, x + s * .75, y + s * .75), fill="#FFC21F")
        for k in range(8):
            a = math.tau * k / 8
            cx, cy = x + s / 2 + math.cos(a) * s * .4, y + s / 2 + math.sin(a) * s * .4
            d.ellipse((cx - s * .07, cy - s * .07, cx + s * .07, cy + s * .07), fill="#FFC21F")
    elif kind == "coins":
        d.ellipse((x + s * .06, y + s * .1, x + s * .94, y + s * .98), fill="#C98300")
        d.ellipse((x + s * .06, y + s * .02, x + s * .94, y + s * .9), fill="#FFC21F")
        d.ellipse((x + s * .2, y + s * .16, x + s * .8, y + s * .76), fill="#FFE27A")
        d.rounded_rectangle((x + s * .44, y + s * .28, x + s * .56, y + s * .64), radius=s * .05, fill="#C98300")
    elif kind == "villagers":
        d.rounded_rectangle((x + s * .16, y + s * .54, x + s * .84, y + s * 1.2), radius=s * .3, fill="#3F8BF0")
        d.rectangle((x, y + s * .98, x + s, y + s * 1.25), fill="#FFFFFF")
        d.ellipse((x + s * .25, y + s * .06, x + s * .75, y + s * .56), fill="#F0B27E")
        d.pieslice((x + s * .22, y + s * .02, x + s * .78, y + s * .56), 180, 360, fill="#5A3420")
    elif kind == "height":  # an up arrow over a cloud
        d.ellipse((x + s * .05, y + s * .62, x + s * .55, y + s * 1.0), fill="#DDEBFF")
        d.ellipse((x + s * .4, y + s * .55, x + s * .95, y + s * 1.0), fill="#DDEBFF")
        d.polygon([(x + s * .5, y + s * .0), (x + s * .9, y + s * .42), (x + s * .1, y + s * .42)], fill="#2FBF71")
        d.rectangle((x + s * .38, y + s * .4, x + s * .62, y + s * .78), fill="#2FBF71")
    elif kind == "buildings":
        d.rectangle((x + s * .2, y + s * .45, x + s * .8, y + s * .95), fill="#FFDFB0")
        d.polygon([(x + s * .02, y + s * .52), (x + s * .5, y + s * .04), (x + s * .98, y + s * .52)], fill="#F0544F")
        d.rectangle((x + s * .41, y + s * .62, x + s * .59, y + s * .95), fill="#8A4F2B")


def stats_bar(stats: list[tuple[str, str]], progress: tuple[str, float] | None, accent: str, out_png: Path, show_percent: bool = True) -> None:
    """One slim row of stat pills with icons plus a progress bar, so the island stays in view."""
    top, bar_h = 178, 180
    img = Image.new("RGBA", (W * SS, bar_h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = lambda path, size: _font(path, size * SS)
    box = lambda x0, y0, x1, y1: tuple(v * SS for v in (x0, y0, x1, y1))
    texts = [f"DAY {v}" if k == "Day" else v for k, v in stats[:4]]
    size = 44
    while True:  # shrink until the row fits
        widths = [16 + size * 1.15 + 10 + d.textlength(t, font=f(DISPLAY, size)) / SS + 22 for t in texts]
        if sum(widths) + 14 * (len(widths) - 1) <= W - 80 or size < 26:
            break
        size -= 2
    x = (W - sum(widths) - 14 * (len(widths) - 1)) / 2
    for (label, _), text, w in zip(stats, texts, widths):
        d.rounded_rectangle(box(x, 8, x + w, 86), radius=39 * SS, fill=(20, 24, 56, 90))
        d.rounded_rectangle(box(x, 0, x + w, 78), radius=39 * SS, fill=(255, 255, 255, 255))
        _icon(d, label.lower(), (x + 16) * SS, (39 - size * .56) * SS, size * 1.12 * SS)
        d.text(((x + 16 + size * 1.15 + 10) * SS, 42 * SS), text, font=f(DISPLAY, size), fill=(38, 32, 64), anchor="lm")
        x += w + 14
    if progress:
        label, pct = progress
        x0, x1, y0, h, size = (150, W - 150, 104, 40, 24) if show_percent else (90, W - 90, 102, 64, 40)  # a countdown must be readable
        r = h / 2
        d.rounded_rectangle(box(x0, y0, x1, y0 + h), radius=r * SS, fill=(24, 28, 64, 175))
        fill_to = x0 + 5 + (x1 - x0 - 10) * max(0.05, min(1.0, pct / 100))
        d.rounded_rectangle(box(x0 + 5, y0 + 5, fill_to, y0 + h - 5), radius=(r - 5) * SS, fill=accent)
        d.rounded_rectangle(box(x0 + 14, y0 + 9, fill_to - 9, y0 + 16), radius=4 * SS, fill=(255, 255, 255, 130))
        d.text((W / 2 * SS, (y0 + r + 1) * SS), label.upper() + (f"  {min(100, pct):.0f}%" if show_percent else ""), font=f(DISPLAY, size), fill="white",
               anchor="mm", stroke_width=round(size / 8) * SS, stroke_fill=(24, 28, 64))
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(img.resize((W, bar_h), Image.LANCZOS), (0, top))
    out.save(out_png)


def _heart(d: ImageDraw.ImageDraw, x: float, y: float, s: float, fill) -> None:
    """A heart of half-width s around x, y. Drawn, because the fonts have none."""
    d.ellipse((x - s, y - .75 * s, x + .05 * s, y + .3 * s), fill=fill)
    d.ellipse((x - .05 * s, y - .75 * s, x + s, y + .3 * s), fill=fill)
    d.polygon([(x - .92 * s, y + .1 * s), (x + .92 * s, y + .1 * s), (x, y + 1.15 * s)], fill=fill)


def question_card(question: str, out_png: Path) -> None:
    """The open question at the end, with what happens to the best answer."""
    img = Image.new("RGBA", (W * SS, 560 * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    box = lambda x0, y0, x1, y1: tuple(v * SS for v in (x0, y0, x1, y1))
    size = 84
    while True:  # as big as fits on three lines
        lines, line = [], ""
        for word in question.upper().split():
            if line and d.textlength(f"{line} {word}", font=_font(DISPLAY, size * SS)) > (W - 220) * SS:
                lines, line = lines + [line], word
            else:
                line = f"{line} {word}".strip()
        lines.append(line)
        if len(lines) <= 3 or size <= 44:
            break
        size -= 4
    step, h = size * 1.12, 70 + size * 1.12 * len(lines) + 110
    d.rounded_rectangle(box(60, 14, W - 60, h + 14), radius=48 * SS, fill="#1c4f9e")
    d.rounded_rectangle(box(60, 0, W - 60, h), radius=48 * SS, fill="#2F86FF", outline="white", width=7 * SS)
    for k, text in enumerate(lines):
        d.text((W / 2 * SS, (44 + step * (k + .5)) * SS), text, font=_font(DISPLAY, size * SS), fill="white", anchor="mm", stroke_width=4 * SS, stroke_fill="#1c4f9e")
    y = h - 66
    d.rounded_rectangle(box(100, y - 38, W - 100, y + 38), radius=38 * SS, fill="white")
    _heart(d, 158 * SS, (y - 3) * SS, 24 * SS, (255, 40, 80))
    d.text(((W + 66) / 2 * SS, (y + 2) * SS), "MOST LIKED COMMENT GETS BUILT", font=_font(DISPLAY, 42 * SS), fill=(38, 32, 64), anchor="mm")
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(img.resize((W, 560), Image.LANCZOS), (0, 760))
    out.save(out_png)


def comment_card(platform: str, username: str, text: str, likes: int, out_png: Path) -> None:
    """A top-comment card like the reference channels show when a comment wins."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    body = _font(ROUND, 50)
    text = re.sub("[\u2190-\u2bff\ufe0f\U00010000-\U0010ffff]", "", text)  # the font has no emoji
    lines = textwrap.wrap(text.strip(), width=30)[:4]
    x0, x1 = 70, W - 70
    y1 = 1250  # just above the captions, so the build and Pip's face stay in view
    y0 = y1 - 150 - 62 * len(lines)
    d.rounded_rectangle((x0 + 10, y0 + 14, x1 + 10, y1 + 14), radius=34, fill=(0, 0, 0, 120))
    d.rounded_rectangle((x0, y0, x1, y1), radius=34, fill=(255, 255, 255, 255), outline=(30, 30, 30), width=5)
    badge_color = {"youtube": (255, 40, 40), "instagram": (225, 48, 108), "tiktok": (20, 20, 20)}.get(platform, (80, 80, 255))
    tag = f" MOST LIKED COMMENT · {platform.upper()} "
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
    _heart(d, x1 - 128, y0 + 62, 22, (255, 40, 80))
    d.text((x1 - 100, y0 + 52), _short(likes), font=heart, fill=(60, 60, 70))
    img.save(out_png)


def _short(n: int) -> str:
    return f"{n/1000:.1f}K" if n >= 1000 else str(n)
