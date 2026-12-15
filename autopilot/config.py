"""Loads niche configs and environment settings."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
NICHES_DIR = ROOT / "niches"
OUT_DIR = ROOT / "out"
STATE_DIR = ROOT / "state"


@dataclass
class Niche:
    slug: str
    name: str
    description: str
    audience: str
    tone: str
    topic_feeds: list[str]
    topic_keywords: list[str]
    voice_id: str
    upload_post_profile: str
    platforms: list[str]
    caption_color: str = "#FFD400"
    accent_color: str = "#00E5FF"
    background: tuple[str, str] = ("#0B1020", "#1B2A4A")
    hashtags: list[str] = field(default_factory=list)
    banned_topics: list[str] = field(default_factory=list)
    review_until: str | None = None  # ISO date; videos need approval until this date
    posting_times: list[str] = field(default_factory=lambda: ["12:00", "19:00"])
    timezone: str = "America/Denver"
    target_seconds: int = 65
    ai_clip_seconds: int = 8


def load_niche(slug: str) -> Niche:
    path = NICHES_DIR / f"{slug}.yaml"
    data = yaml.safe_load(path.read_text())
    data["slug"] = slug
    if "background" in data:
        data["background"] = tuple(data["background"])
    return Niche(**data)


def all_niches() -> list[str]:
    return sorted(p.stem for p in NICHES_DIR.glob("*.yaml"))


def env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name, default)
    return value or default
