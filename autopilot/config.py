"""Loads niche configs and environment settings."""
from __future__ import annotations

import hashlib
import json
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
    voice_id: str  # ElevenLabs voice id (paid); leave CHANGE_ME to use the free Kokoro voice
    upload_post_profile: str
    platforms: list[str]
    caption_color: str = "#FFD400"
    accent_color: str = "#00E5FF"
    background: tuple[str, str] = ("#0B1020", "#1B2A4A")
    hashtags: list[str] = field(default_factory=list)
    banned_topics: list[str] = field(default_factory=list)
    review_until: str | None = None  # ISO date; videos need approval until this date
    posting_times: list[str] = field(default_factory=lambda: ["12:00", "19:00"])
    making_times: list[str] = field(default_factory=list)  # UTC, when its episode is made; only scripts/due_niches.py reads it
    start_fresh: bool = False  # a new series with no saved story yet (scripts/private_state.py); take it out after the first episode
    timezone: str = "America/Denver"
    target_seconds: int = 65
    kokoro_voice: str = "am_michael"  # free voice: am_adam, am_eric, am_liam, am_onyx, af_heart, af_bella, af_nova...
    kokoro_speed: float = 1.0
    gemini_voice: str = ""  # expressive Gemini voice (free tier of the same key): Puck, Fenrir, Sadachbia, Laomedeia...; Kokoro is the backup
    format: str = "explainer"  # explainer | series | find_it
    visual_style: str = ""  # style bible added to every image prompt (series, find_it)
    zernio_accounts: dict = field(default_factory=dict)  # {instagram: username, facebook: Page name} for autopilot/zernio.py
    series: dict = field(default_factory=dict)  # premise, hero, counter for the series format
    ai_clip_seconds: int = 8
    research_queries: list[str] = field(default_factory=list)  # YouTube searches that find similar channels
    rival_channels: list[str] = field(default_factory=list)  # YouTube handles to watch every week


def villagers_from(niche: "Niche") -> list[str]:
    """The platforms whose viewers live on this island. A follower on one platform never shows up on another's."""
    return (niche.series if niche else {}).get("villagers_from") or ["youtube"]


def private_id(who: str) -> str:
    """How a handle or channel id is written in never_name, so the list itself names nobody: python -m autopilot.config <handle>"""
    return hashlib.sha256(who.strip().lstrip("@").lower().encode()).hexdigest()[:16]


def never_named(niche: "Niche", *who: str) -> bool:
    """True for someone who asked never to be shown or read out."""
    never = set((niche.series if niche else {}).get("never_name") or [])
    return any(w and private_id(w) in never for w in who)


def load_niche(slug: str) -> Niche:
    path = NICHES_DIR / f"{slug}.yaml"
    data = yaml.safe_load(path.read_text())
    data["slug"] = slug
    if "background" in data:
        data["background"] = tuple(data["background"])
    return Niche(**data)


def all_niches() -> list[str]:
    return sorted(p.stem for p in NICHES_DIR.glob("*.yaml"))


_SECRETS: dict | None = None


def env(name: str, default: str | None = None) -> str | None:
    """Environment variable, or a GitHub secret passed in as SECRETS_JSON."""
    global _SECRETS
    value = os.environ.get(name)
    if value:
        return value
    if _SECRETS is None:
        try:
            _SECRETS = json.loads(os.environ.get("SECRETS_JSON") or "{}")
        except ValueError:
            _SECRETS = {}
    return _SECRETS.get(name) or default


def niche_env(name: str, niche: "Niche") -> str | None:
    """Per-niche credential (NAME_AI_TOOLS) with a shared fallback (NAME)."""
    return env(f"{name}_{niche.slug.upper().replace('-', '_')}") or env(name)


if __name__ == "__main__":
    import sys
    print(private_id(sys.argv[1]))
