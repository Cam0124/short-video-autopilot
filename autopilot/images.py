"""Still images from Gemini (Nano Banana 2), with a drawn placeholder when no key is set."""
from __future__ import annotations

import base64
import hashlib
import random
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter

from .config import env

API = "https://generativelanguage.googleapis.com/v1/models/{model}:generateContent"


def generate(prompt: str, out_png: Path, aspect: str = "9:16", size: str = "2K") -> bool:
    key = env("GEMINI_API_KEY")
    if not key:
        placeholder(prompt, out_png, aspect)
        return False
    model = env("IMAGE_MODEL", "gemini-3.1-flash-image")
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["TEXT", "IMAGE"],
            "responseFormat": {"image": {"aspectRatio": aspect, "imageSize": size}},
        },
    }
    try:
        r = requests.post(API.format(model=model), headers={"x-goog-api-key": key}, json=body, timeout=300)
        r.raise_for_status()
        for cand in r.json().get("candidates", []):
            for part in cand.get("content", {}).get("parts", []):
                if part.get("thought"):
                    continue
                data = part.get("inlineData") or part.get("inline_data")
                if data and data.get("data"):
                    out_png.write_bytes(base64.b64decode(data["data"]))
                    Image.open(out_png).convert("RGB").save(out_png)
                    return True
        print("[images] response had no image")
    except Exception as exc:
        print(f"[images] generation failed: {exc}")
    placeholder(prompt, out_png, aspect)
    return False


def placeholder(prompt: str, out_png: Path, aspect: str = "9:16") -> None:
    """A busy abstract scene so layouts and timing can be tested without an API key."""
    w, h = (1080, 1920) if aspect == "9:16" else (1080, 1080)
    seed = int(hashlib.md5(prompt.encode()).hexdigest()[:8], 16)
    rnd = random.Random(seed)
    img = Image.new("RGB", (w, h), (rnd.randint(30, 90), rnd.randint(30, 90), rnd.randint(60, 120)))
    d = ImageDraw.Draw(img)
    for _ in range(260):
        x, y, s = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(20, 140)
        color = tuple(rnd.randint(40, 230) for _ in range(3))
        shape = rnd.random()
        if shape < 0.4:
            d.ellipse([x, y, x + s, y + s], fill=color)
        elif shape < 0.8:
            d.rectangle([x, y, x + s, y + s * rnd.uniform(0.5, 1.5)], fill=color)
        else:
            d.polygon([(x, y), (x + s, y + s), (x - s, y + s)], fill=color)
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    img.save(out_png)
