"""Finds the best-performing recent Shorts from channels making similar videos.

Searches YouTube with the niche's research_queries and saves the results, most viewed
first, to state/research/<niche>.json. Each query costs 100 of the 10,000 daily API units.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from . import direct
from .config import STATE_DIR, Niche
from .stats import _get

DAYS = 90
MAX_SECONDS = 180  # YouTube's limit for a Short


def _seconds(iso: str) -> int:
    d, h, m, s = (int(x or 0) for x in re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", iso).groups())
    return d * 86400 + h * 3600 + m * 60 + s


def _batches(ids: list[str]):
    for i in range(0, len(ids), 50):
        yield ",".join(ids[i:i + 50])


def collect(niche: Niche) -> dict:
    token = direct._yt_token(niche)
    if not token:
        raise RuntimeError(f"no YouTube credentials for {niche.slug}")
    now = datetime.now(timezone.utc)
    after = (now - timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found: dict[str, list[str]] = {}
    for q in niche.research_queries:
        for item in _get(token, "search", part="id", q=q, type="video", videoDuration="short", order="viewCount",
                         publishedAfter=after, relevanceLanguage="en", maxResults=50):
            found.setdefault(item["id"]["videoId"], []).append(q)

    videos = []
    for ids in _batches(list(found)):
        for v in _get(token, "videos", part="snippet,statistics,contentDetails", id=ids):
            secs = _seconds(v["contentDetails"].get("duration", "PT0S"))
            if not 0 < secs <= MAX_SECONDS:
                continue
            s, sn = v["statistics"], v["snippet"]
            videos.append({"id": v["id"], "title": sn["title"], "channel": sn["channelTitle"], "channel_id": sn["channelId"],
                           "published": sn["publishedAt"], "seconds": secs, "views": int(s.get("viewCount", 0)),
                           "likes": int(s.get("likeCount", 0)), "comments": int(s.get("commentCount", 0)),
                           "description": sn.get("description", "")[:300], "queries": found[v["id"]]})
    channels = {}
    for ids in _batches(sorted({v["channel_id"] for v in videos})):
        for c in _get(token, "channels", part="snippet,statistics", id=ids):
            channels[c["id"]] = {"name": c["snippet"]["title"], "handle": c["snippet"].get("customUrl", ""),
                                 "created": c["snippet"]["publishedAt"][:10],
                                 "subscribers": int(c["statistics"].get("subscriberCount", 0)),
                                 "video_count": int(c["statistics"].get("videoCount", 0))}
    videos.sort(key=lambda v: v["views"], reverse=True)
    data = {"at": now.isoformat(timespec="seconds"), "days": DAYS, "channels": channels, "videos": videos}
    p = STATE_DIR / "research" / f"{niche.slug}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1, ensure_ascii=False))
    return data


def report(niche: Niche, data: dict, limit: int = 40) -> str:
    lines = [f"## Similar Shorts, last {data['days']} days: {niche.name}", "",
             "| Views | Likes | Comments | Sec | Channel | Title |", "| --- | --- | --- | --- | --- | --- |"]
    for v in data["videos"][:limit]:
        title, channel = v["title"].replace("|", "/"), v["channel"].replace("|", "/")
        lines.append(f"| {v['views']:,} | {v['likes']:,} | {v['comments']:,} | {v['seconds']} | {channel} | "
                     f"[{title}](https://youtube.com/shorts/{v['id']}) |")
    return "\n".join(lines)
