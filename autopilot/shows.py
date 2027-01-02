"""Numbers for the shows that stats.py doesn't cover, and views at the same age for all of them.

    python -m autopilot.shows

The Why Department (its own YouTube channel) goes to state/stats/why-department.json, its Facebook Page to why-department-facebook.json. Every Instagram and Facebook account
that a niche file names goes to state/stats/<niche>-<platform>.json. The run log and these files are public: only posts
that are already out are written down, and accounts that no niche file names are never mentioned.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from statistics import median
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import requests

from . import stats, zernio
from .config import STATE_DIR, all_niches, load_niche

WHY = "why-department"
PAGE_START = "2026-12-29"   # the Facebook Page is newer than this
AGES = (6, 24, 48)   # hours after posting
EASTERN = ZoneInfo("America/New_York")


def _why_token() -> str:
    """Only ever The Why Department's own token (see why/youtube.py), never the island's."""
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN_WHY"], "grant_type": "refresh_token"})
    if not r.ok:
        raise RuntimeError(f"Google refused The Why Department's token ({r.status_code})")
    return r.json()["access_token"]


def why_department(now: datetime) -> dict:
    token = _why_token()
    found = stats._get(token, "channels", part="snippet,statistics,contentDetails", mine="true")
    if len(found) != 1 or found[0]["snippet"]["title"].strip().lower() != "the why department":
        raise RuntimeError("the token opens a different channel")
    data, c = stats.load(WHY), found[0]["statistics"]
    data["channel"].append({"at": _stamp(now), "subscribers": int(c.get("subscriberCount", 0)), "views": int(c.get("viewCount", 0))})
    uploads = found[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [i["contentDetails"]["videoId"] for i in stats._get(token, "playlistItems", part="contentDetails", playlistId=uploads, maxResults=50)]
    for item in stats._get(token, "videos", part="snippet,statistics,status", id=",".join(ids)) if ids else []:
        if item["status"]["privacyStatus"] == "public":   # drafts and scheduled videos stay secret
            s = item["statistics"]
            _add(data, item["id"], item["snippet"]["title"], item["snippet"]["publishedAt"], now,
                 views=s.get("viewCount"), likes=s.get("likeCount"), comments=s.get("commentCount"))
    return data


def social(niche, platform: str, now: datetime) -> dict:
    """An Instagram or Facebook account through Zernio."""
    name = zernio._plain(niche.zernio_accounts[platform])
    ours = [a for a in zernio.accounts(niche) if a["platform"] == platform
            and name in (zernio._plain(a.get("username") or ""), zernio._plain(a.get("displayName") or ""))]
    if not ours:
        raise RuntimeError("the account isn't connected in Zernio")
    data, account = stats.load(f"{niche.slug}-{platform}"), ours[0]["_id"]
    got = zernio._json(zernio._call(niche, "GET", "/accounts/follower-stats", params={"accountIds": account})).get("accounts", [])
    if got and got[0].get("currentFollowers") is not None:
        data["channel"].append({"at": _stamp(now), "subscribers": int(got[0]["currentFollowers"]), "views": 0})
    reply = zernio._json(zernio._call(niche, "GET", "/analytics", params={"accountId": account, "platform": platform, "limit": 100}))
    posts = reply.get("posts", [])
    print(f"{niche.slug}-{platform}: {len(posts)} posts, analytics access={reply.get('hasAnalyticsAccess')} off={reply.get('analyticsOff')} "
          f"followers known={bool(got)} fields={sorted(posts[0]) if posts else sorted(reply)}")
    # A video that also goes out as a story is listed twice, and pictures have no text: neither is an episode of its own
    counts = lambda text: bool(text) and not text.startswith("Story: ")
    data["videos"] = {k: v for k, v in data["videos"].items() if counts(v["title"])}
    for p in posts:
        if not counts((p.get("content") or "").strip()):
            continue
        per = next((x for x in p.get("platforms") or p.get("platformAnalytics") or [] if x.get("platform") == platform), {})
        a, published = per.get("analytics") or p.get("analytics"), p.get("publishedAt")
        ident = p.get("latePostId") or p.get("postId") or p.get("_id")
        if a and published and ident and stats._time(published) <= now:
            _add(data, ident, (p.get("content") or "").strip().split("\n")[0][:100], published, now,
                 views=a.get("views") or a.get("impressions"), likes=a.get("likes"), comments=a.get("comments"))
            data["videos"][ident].update(_watched(a))
    return data


def _watched(a: dict) -> dict:
    """How long people watch, and the share still there along the way. Meta counts seconds, or 40 equal steps for a longer video."""
    curve = [v for _, v in sorted(((int(k), v) for k, v in (a.get("retentionCurve") or {}).items()))]
    ms = a.get("igReelsAvgWatchTime")   # Zernio uses the Instagram name for Facebook as well
    return ({"watched_seconds": round(ms / 1000, 1)} if ms else {}) | ({"still_watching": curve} if curve else {})


def _stamp(now: datetime) -> str:
    return now.isoformat(timespec="seconds")


def _add(data: dict, ident: str, title: str, published: str, now: datetime, **counts) -> None:
    v = data["videos"].setdefault(ident, {"snapshots": []})
    v.update(title=title, published=published)
    if stats.due(v, now):
        v["snapshots"].append({"at": _stamp(now), **{k: int(n or 0) for k, n in counts.items()}})


def views_at(video: dict, hours: float) -> int | None:
    """Views when the video was this old, read between the two snapshots around that moment. None when they are too far apart."""
    born = stats._time(video["published"])
    points = [(0.0, 0)] + [((stats._time(s["at"]) - born).total_seconds() / 3600, s["views"]) for s in video["snapshots"]]
    for (a, x), (b, y) in zip(points, points[1:]):
        if a <= hours <= b and b > a:
            return round(x + (y - x) * (hours - a) / (b - a)) if b - a <= max(7, hours / 2) else None
    return None


def compare(slug: str, data: dict) -> str:
    """Every video at the same ages, then the middle value for each posting time."""
    lines = [f"### {slug}: views at the same age", "", "| Posted (Eastern) | Video | " + " | ".join(f"{h} h" for h in AGES) + " | Now |",
             "| --- | --- |" + " --- |" * (len(AGES) + 1)]
    slots: dict[str, list] = {}
    for v in sorted(data["videos"].values(), key=lambda v: v["published"], reverse=True):
        if not v["snapshots"]:
            continue
        when, views = stats._time(v["published"]).astimezone(EASTERN), [views_at(v, h) for h in AGES]
        slots.setdefault(when.strftime("%I %p").lstrip("0"), []).append(views)
        cells = ["" if n is None else str(n) for n in views] + [str(v["snapshots"][-1]["views"])]
        lines.append(f"| {when:%b %d, %H:%M} | {v['title'].replace('|', '/')} | " + " | ".join(cells) + " |")
    lines += ["", "| Posting hour | " + " | ".join(f"middle at {h} h" for h in AGES) + " |", "| --- |" + " --- |" * len(AGES)]
    for slot, rows in sorted(slots.items()):
        known = [[n for n in column if n is not None] for column in zip(*rows)]
        lines.append(f"| {slot} | " + " | ".join(f"{median(k):.0f} ({len(k)})" if k else "" for k in known) + " |")
    return "\n".join(lines) + "\n"


def page_views(now: datetime) -> dict:
    """The Why Department's Facebook Page. Next to the videos, Meta gives totals for the whole Page.
    They can lag up to two days."""
    page = SimpleNamespace(slug=WHY, zernio_accounts={"facebook": "The Why Department"})
    data = social(page, "facebook", now)
    account = next(a["_id"] for a in zernio.accounts(page) if a["platform"] == "facebook" and zernio._plain(a.get("displayName") or "") == "the why department")
    got = zernio._json(zernio._call(page, "GET", "/analytics/facebook/page-insights", params={
        "accountId": account, "metrics": "page_media_view,page_video_views,page_follows", "fromDate": max(PAGE_START, (now - timedelta(days=88)).strftime("%Y-%m-%d")),
        "toDate": now.strftime("%Y-%m-%d")}))["metrics"]
    total = lambda name: int((got.get(name) or {}).get("total") or 0)
    if data["channel"] and data["channel"][-1]["at"] == _stamp(now):
        data["channel"].pop()
    data["channel"].append({"at": _stamp(now), "subscribers": total("page_follows"), "views": total("page_media_view"), "video_views": total("page_video_views")})
    print(f"{WHY}-facebook: {data['channel'][-1]}")
    return data


def main() -> int:
    now, bad = datetime.now(timezone.utc), 0
    jobs = [(WHY, lambda: why_department(now)), (f"{WHY}-facebook", lambda: page_views(now))]
    for niche in map(load_niche, all_niches()):
        jobs += [(f"{niche.slug}-{p}", lambda n=niche, p=p: social(n, p, now)) for p in niche.zernio_accounts if p in zernio.PLATFORMS]
    for slug, job in jobs:
        try:   # one show that fails must not cost the others their numbers
            stats.save(slug, job())
        except Exception as exc:
            print(f"::warning::{slug}: {type(exc).__name__} {str(exc)[:200]}")
            bad += 1
    for p in sorted((STATE_DIR / "stats").glob("*.json")):
        print(compare(p.stem, stats.load(p.stem)))
    return 1 if bad == len(jobs) else 0


if __name__ == "__main__":
    sys.exit(main())
