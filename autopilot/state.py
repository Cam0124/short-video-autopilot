"""Tracks which topics each niche has already covered, so videos never repeat."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from .config import STATE_DIR


def _path(slug: str):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    return STATE_DIR / f"{slug}.json"


def load(slug: str) -> dict:
    p = _path(slug)
    if p.exists():
        return json.loads(p.read_text())
    return {"videos": []}


def save(slug: str, state: dict) -> None:
    _path(slug).write_text(json.dumps(state, indent=2))


def normalize(title: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", title.lower()).strip()


def covered_titles(slug: str, limit: int = 200) -> list[str]:
    return [v["topic"] for v in load(slug)["videos"][-limit:]]


def record(slug: str, video_id: str, topic: str, title: str, status: str, extra: dict | None = None) -> None:
    state = load(slug)
    state["videos"].append({**(extra or {}),
        "id": video_id,
        "topic": topic,
        "title": title,
        "status": status,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    save(slug, state)


def set_status(slug: str, video_id: str, status: str, extra: dict | None = None) -> None:
    state = load(slug)
    for v in state["videos"]:
        if v["id"] == video_id:
            v["status"] = status
            v.update(extra or {})
    save(slug, state)
