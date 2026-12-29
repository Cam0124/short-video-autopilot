"""Records how each posted video is doing and says whether the niche is working.

Totals through the day go to state/stats/<niche>.json. The verdict uses views at a fixed age
(MATURE_DAYS), so a new video is never compared with one that had longer to grow.

Bar: vidIQ (July 2026, 367k new Shorts channels) puts the median early Short at about
1,300 views after 30 days. That sample leaves out channels that quit early, so it runs
high; the "change" line is set well under it. The exact cut-offs are our own judgment.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from statistics import median

import requests

from . import direct, state
from .config import STATE_DIR, Niche

API = "https://www.googleapis.com/youtube/v3"
MATURE_DAYS = 3
FIRST_READ = 10     # mature videos before an early read
DECIDE = 20         # mature videos before recommending a change
KEEP_MEDIAN, KEEP_BEST = 1000, 10000
CHANGE_MEDIAN, CHANGE_BEST = 300, 2000


def _path(slug: str):
    return STATE_DIR / "stats" / f"{slug}.json"


def load(slug: str) -> dict:
    p = _path(slug)
    return json.loads(p.read_text()) if p.exists() else {"channel": [], "videos": {}}


def save(slug: str, data: dict) -> None:
    _path(slug).parent.mkdir(parents=True, exist_ok=True)
    _path(slug).write_text(json.dumps(data, indent=1))


def due(video: dict, now: datetime) -> bool:
    """Every run writes down a new video. Once it is 4 days old, once a day is enough."""
    if not video["snapshots"] or now - _time(video["published"]) < timedelta(days=4):
        return True
    return now - _time(video["snapshots"][-1]["at"]) > timedelta(hours=20)


def _get(token: str, resource: str, **params) -> list[dict]:
    r = requests.get(f"{API}/{resource}", headers={"Authorization": f"Bearer {token}"}, params=params, timeout=30)
    r.raise_for_status()
    return r.json().get("items", [])


def _save(slug: str, data: dict) -> dict:
    p = _path(slug)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1))
    return data


def _followers_only(niche: Niche) -> dict:
    """An island on another platform: only its follower count, which is its height (height.py)."""
    data, n = load(niche.slug), direct.follower_count(niche)
    if n is not None:
        data["channel"].append({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "subscribers": n, "views": 0})
    return _save(niche.slug, data)


def collect(niche: Niche) -> dict:
    """Add one snapshot of the channel and every public video this niche posted."""
    if "youtube" not in niche.platforms:
        return _followers_only(niche)
    token = direct._yt_token(niche)
    if not token:
        raise RuntimeError(f"no YouTube credentials for {niche.slug}")
    data = load(niche.slug)
    now = datetime.now(timezone.utc)
    stamp = now.isoformat(timespec="seconds")

    channel = _get(token, "channels", part="statistics", mine="true")
    if not channel:
        raise RuntimeError("YouTube returned no channel for these credentials")
    c = channel[0]["statistics"]
    data["channel"].append({"at": stamp, "subscribers": int(c.get("subscriberCount", 0)), "views": int(c.get("viewCount", 0))})

    ids = [v["post_ids"]["youtube"] for v in state.load(niche.slug)["videos"] if (v.get("post_ids") or {}).get("youtube")]
    for i in range(0, len(ids), 50):
        for item in _get(token, "videos", part="snippet,statistics,status", id=",".join(ids[i:i + 50])):
            if item["status"]["privacyStatus"] != "public":
                continue
            s = item["statistics"]
            v = data["videos"].setdefault(item["id"], {"snapshots": []})
            v.update(title=item["snippet"]["title"], published=item["snippet"]["publishedAt"])
            if not due(v, datetime.now(timezone.utc)):
                continue
            v["snapshots"].append({"at": stamp, "views": int(s.get("viewCount", 0)),
                                   "likes": int(s.get("likeCount", 0)), "comments": int(s.get("commentCount", 0))})
    return _save(niche.slug, data)


def _time(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def mature_views(data: dict) -> list[int]:
    """Views at the first snapshot after each video turned MATURE_DAYS old, oldest video first."""
    out = []
    for v in sorted(data["videos"].values(), key=lambda v: v["published"]):
        ready = _time(v["published"]) + timedelta(days=MATURE_DAYS)
        snap = next((s for s in v["snapshots"] if _time(s["at"]) >= ready), None)
        if snap:
            out.append(snap["views"])
    return out


def verdict(data: dict) -> tuple[str, str]:
    """(too_early | keep | improve | change, reason)"""
    views = mature_views(data)
    n = len(views)
    if n < FIRST_READ:
        return "too_early", f"{n} of {FIRST_READ} videos are {MATURE_DAYS}+ days old"
    mid, best = median(views), max(views)
    half = n // 2
    rising = median(views[half:]) >= 1.5 * max(1, median(views[:half]))
    why = f"median {mid:.0f} and best {best} views at {MATURE_DAYS} days, over {n} videos" + (", rising" if rising else "")
    if mid >= KEEP_MEDIAN or best >= KEEP_BEST:
        return "keep", why
    if n >= DECIDE and mid < CHANGE_MEDIAN and best < CHANGE_BEST and not rising:
        return "change", why
    return "improve", why


def report(niche: Niche, data: dict) -> str:
    call, why = verdict(data)
    ch = data["channel"][-1] if data["channel"] else {"subscribers": 0, "views": 0}
    lines = [f"## {niche.name}", "", f"**{call.replace('_', ' ')}**: {why}", "",
             f"{ch['subscribers']} subscribers, {ch['views']} channel views", "",
             "| Published | Video | Views | Likes | Comments |", "| --- | --- | --- | --- | --- |"]
    for v in sorted(data["videos"].values(), key=lambda v: v["published"], reverse=True):
        s = v["snapshots"][-1]
        title = v["title"].replace("|", "/")
        lines.append(f"| {v['published'][:10]} | {title} | {s['views']} | {s['likes']} | {s['comments']} |")
    return "\n".join(lines)
