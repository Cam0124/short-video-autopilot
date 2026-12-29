"""Saves what viewers brought since the last episode, for the Claude session that writes the next one.

  python -m autopilot.brief tiny-island      (runs on GitHub, which holds the YouTube login)

The file holds untrusted text from strangers. It lands in state/brief/<niche>.json; see WRITING.md for what happens next."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import direct, engage, state
from .config import STATE_DIR, Niche, load_niche, never_named, villagers_from

VIDEOS = 6  # the most recent posted videos, the same ones engage.reply_round looks at


def path(slug: str) -> Path:
    return STATE_DIR / "brief" / f"{slug}.json"


def collect(niche: Niche) -> dict:
    posted = [v for v in state.load(niche.slug)["videos"][-VIDEOS:] if v.get("status") in ("scheduled", "posted")]
    subs = direct.subscribers(niche) if "youtube" in villagers_from(niche) else None  # the login is one channel's, not this island's
    hide = lambda c: {**c, "user": "", "user_id": ""} if never_named(niche, c.get("user"), c.get("user_id")) else c
    return {"made": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "comments": {v["id"]: [hide(c) for c in engage.comments(niche, v)[:100]] for v in posted},
            "subscribers": subs and [s for s in subs if not never_named(niche, s["id"], s["handle"])]}


if __name__ == "__main__":
    got = collect(load_niche(sys.argv[1]))
    path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True)
    path(sys.argv[1]).write_text(json.dumps(got, indent=1))
    print(f"[brief] {sum(map(len, got['comments'].values()))} comments on {len(got['comments'])} videos, "
          f"{len(got['subscribers'] or [])} named subscribers")
