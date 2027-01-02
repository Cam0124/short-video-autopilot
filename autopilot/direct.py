"""Free posting through each platform's official API (no posting service).

YouTube: Data API v3 resumable upload, scheduled with publishAt.
Instagram: Graph API Reels with resumable upload.
Facebook: Page Reels API.
Both go through Zernio (zernio.py) instead when ZERNIO_API_KEY is set, which can also schedule them.
TikTok: only audited apps may post publicly, so TikTok videos go to a manual
queue (a GitHub issue with the file and caption) instead.

Credentials are per niche: e.g. YT_REFRESH_TOKEN_AI_TOOLS, falling back to
YT_REFRESH_TOKEN. See README for how to get them.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from . import zernio
from .config import Niche, niche_env, villagers_from

GRAPH = "https://graph.facebook.com/{v}"
RUPLOAD = "https://rupload.facebook.com"


# ---------------- YouTube ----------------

def _yt_token(niche: Niche) -> str | None:
    cid, secret, refresh = (niche_env(n, niche) for n in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    if not (cid and secret and refresh):
        return None
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": cid, "client_secret": secret, "refresh_token": refresh, "grant_type": "refresh_token"})
    r.raise_for_status()
    return r.json()["access_token"]


def youtube(niche: Niche, video: Path, title: str, description: str, tags: list[str], when: datetime | None) -> dict:
    token = _yt_token(niche)
    if not token:
        return {"skipped": "no YouTube credentials"}
    status = {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}
    if when and when > datetime.now(timezone.utc):
        status.update(privacyStatus="private", publishAt=when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    meta = {"snippet": {"title": title[:100], "description": description[:4900], "tags": tags[:15], "categoryId": "24" if getattr(niche, "format", "") == "series" else "28"},
            "status": status}
    init = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(video.stat().st_size)},
        data=json.dumps(meta), timeout=60)
    init.raise_for_status()
    with video.open("rb") as fh:
        up = requests.put(init.headers["Location"], headers={"Content-Type": "video/mp4"}, data=fh, timeout=900)
    up.raise_for_status()
    return {"platform": "youtube", "post_id": up.json()["id"], "publish_at": status.get("publishAt")}


def youtube_comments(niche: Niche, video_id: str) -> list[dict]:
    token = _yt_token(niche)
    if not token:
        return []
    items, page = [], None
    for _ in range(10):  # YouTube can't sort by likes, so read up to 1,000 comments and sort them ourselves
        r = requests.get("https://www.googleapis.com/youtube/v3/commentThreads", timeout=30,
                         headers={"Authorization": f"Bearer {token}"},
                         params={"part": "snippet", "videoId": video_id, "order": "relevance", "maxResults": 100, "textFormat": "plainText", "pageToken": page})
        if r.status_code >= 400:
            break
        items += r.json().get("items", [])
        page = r.json().get("nextPageToken")
        if not page:
            break
    out = []
    for item in items:
        top = item["snippet"]["topLevelComment"]
        out.append({"platform": "youtube", "post_id": video_id, "id": top["id"],
                    "user": top["snippet"].get("authorDisplayName", "").lstrip("@"),
                    "user_id": top["snippet"].get("authorChannelId", {}).get("value", ""),
                    "own": top["snippet"].get("authorChannelId", {}).get("value") == item["snippet"].get("channelId"),
                    "text": top["snippet"].get("textDisplay", ""), "likes": top["snippet"].get("likeCount", 0)})
    return out


def subscribers(niche: Niche) -> list[dict] | None:
    """The channel's subscribers as {id, title, handle}, newest first. None if they can't be read.

    YouTube only names people whose subscriptions are public, and only the latest 1,000."""
    token = _yt_token(niche)
    if not token:
        return None
    api, headers = "https://www.googleapis.com/youtube/v3", {"Authorization": f"Bearer {token}"}
    out, page = [], None
    while True:
        r = requests.get(f"{api}/subscriptions", headers=headers, timeout=30,
                         params={"part": "subscriberSnippet", "myRecentSubscribers": "true", "maxResults": 50, "pageToken": page})
        if r.status_code >= 400:
            print(f"[direct] subscriber names unavailable: {r.status_code} {r.text[:200]}")
            return None
        for item in r.json().get("items", []):
            who = item.get("subscriberSnippet", {})
            if who.get("channelId"):
                out.append({"id": who["channelId"], "title": who.get("title", ""), "handle": ""})
        page = r.json().get("nextPageToken")
        if not page or len(out) >= 1000:
            break
    for k in range(0, len(out), 50):  # handles are what viewers see next to comments
        batch = {p["id"]: p for p in out[k:k + 50]}
        r = requests.get(f"{api}/channels", headers=headers, timeout=30, params={"part": "snippet", "id": ",".join(batch), "maxResults": 50})
        for item in r.json().get("items", []) if r.ok else []:
            batch[item["id"]]["handle"] = item["snippet"].get("customUrl", "").lstrip("@")
    return out


def youtube_reply(niche: Niche, comment_id: str, message: str) -> bool:
    token = _yt_token(niche)
    r = requests.post("https://www.googleapis.com/youtube/v3/comments?part=snippet", timeout=30,
                      headers={"Authorization": f"Bearer {token}"},
                      json={"snippet": {"parentId": comment_id, "textOriginal": message}})
    return r.ok


# ---------------- Instagram & Facebook ----------------

def _graph(niche: Niche) -> tuple[str, str | None]:
    return GRAPH.format(v=niche_env("META_GRAPH_VERSION", niche) or "v23.0"), niche_env("META_PAGE_TOKEN", niche)


def instagram(niche: Niche, video: Path, caption: str) -> dict:
    base, token = _graph(niche)
    ig_user = niche_env("IG_USER_ID", niche)
    if not (token and ig_user):
        return {"skipped": "no Instagram credentials"}
    c = requests.post(f"{base}/{ig_user}/media", timeout=60, data={
        "media_type": "REELS", "upload_type": "resumable", "caption": caption[:2200],
        "share_to_feed": "true", "access_token": token})
    c.raise_for_status()
    container = c.json()["id"]
    v = base.rsplit("/", 1)[-1]
    with video.open("rb") as fh:
        u = requests.post(f"{RUPLOAD}/ig-api-upload/{v}/{container}", data=fh, timeout=900, headers={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(video.stat().st_size)})
    u.raise_for_status()
    for _ in range(60):  # wait for Instagram to process the video
        s = requests.get(f"{base}/{container}", params={"fields": "status_code", "access_token": token}, timeout=30).json()
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram processing failed: {s}")
        time.sleep(10)
    p = requests.post(f"{base}/{ig_user}/media_publish", data={"creation_id": container, "access_token": token}, timeout=60)
    p.raise_for_status()
    return {"platform": "instagram", "post_id": p.json()["id"]}


def facebook(niche: Niche, video: Path, caption: str) -> dict:
    base, token = _graph(niche)
    page = niche_env("FB_PAGE_ID", niche)
    if not (token and page):
        return {"skipped": "no Facebook credentials"}
    s = requests.post(f"{base}/{page}/video_reels", data={"upload_phase": "start", "access_token": token}, timeout=60)
    s.raise_for_status()
    vid, url = s.json()["video_id"], s.json()["upload_url"]
    with video.open("rb") as fh:
        u = requests.post(url, data=fh, timeout=900, headers={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(video.stat().st_size)})
    u.raise_for_status()
    f = requests.post(f"{base}/{page}/video_reels", timeout=60, data={
        "upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
        "description": caption[:2200], "access_token": token})
    f.raise_for_status()
    return {"platform": "facebook", "post_id": vid}


def meta_comments(niche: Niche, platform: str, media_id: str) -> list[dict]:
    base, token = _graph(niche)
    if not token:
        return []
    fields = "id,text,like_count,username" if platform == "instagram" else "id,message,like_count,from"
    r = requests.get(f"{base}/{media_id}/comments", params={"fields": fields, "limit": 100, "access_token": token}, timeout=30)
    if r.status_code >= 400:
        return []
    return [{"platform": platform, "post_id": media_id, "id": c["id"], "text": c.get("text") or c.get("message", ""),
             "user": c.get("username") or (c.get("from") or {}).get("name", "viewer"),
             "likes": c.get("like_count", 0)} for c in r.json().get("data", [])]


def follower_count(niche: Niche) -> int | None:
    """Followers on this island's own platforms (villagers_from), for the 'every follower adds...' mechanic."""
    total, found, home = 0, False, villagers_from(niche)
    try:
        token = _yt_token(niche) if "youtube" in home else None
        if token:
            r = requests.get("https://www.googleapis.com/youtube/v3/channels", timeout=30,
                             headers={"Authorization": f"Bearer {token}"}, params={"part": "statistics", "mine": "true"})
            items = r.json().get("items", []) if r.ok else []
            if items:
                total += int(items[0]["statistics"].get("subscriberCount", 0))
                found = True
    except Exception as exc:
        print(f"[direct] YouTube follower count failed: {exc}")
    if not set(home) & set(zernio.PLATFORMS):
        return total if found else None
    if zernio.enabled(niche):
        try:
            return total + zernio.followers(niche, home)
        except Exception as exc:
            print(f"[direct] Instagram and Facebook follower counts failed: {exc}")
            return total if found else None
    try:
        base, token = _graph(niche)
        ig_user = niche_env("IG_USER_ID", niche)
        if token and ig_user:
            r = requests.get(f"{base}/{ig_user}", params={"fields": "followers_count", "access_token": token}, timeout=30)
            if r.ok:
                total += int(r.json().get("followers_count", 0))
                found = True
    except Exception as exc:
        print(f"[direct] Instagram follower count failed: {exc}")
    return total if found else None


def meta_reply(niche: Niche, platform: str, comment_id: str, message: str) -> bool:
    base, token = _graph(niche)
    edge = "replies" if platform == "instagram" else "comments"
    r = requests.post(f"{base}/{comment_id}/{edge}", data={"message": message, "access_token": token}, timeout=30)
    return r.ok


# ---------------- all platforms ----------------

def _for_meta(niche: Niche, platform: str, text: str) -> str:
    """Instagram and Facebook have followers, not subscribers, and don't say who they are: "add me" is the only way in,
    and only where the island is that platform's own."""
    from .island import ADD_ME_PINNED, ASK_RULES_TEXT, RULES_TEXT  # not at the top: island loads the whole renderer
    own = platform in villagers_from(niche)
    join = "Comment 'add me' to join the village with your name overhead. " if own else "The villagers with names are our YouTube subscribers. "
    # Meta's advice for the post text: about this video, no more than five hashtags
    body, _, last = text.rpartition("\n")
    if last.startswith("#"):
        tags = list(dict.fromkeys("#reels" if t.lower() == "#shorts" else t for t in last.split()))
        text = f"{body}\n{' '.join(tags[:5])}"
    text = text.replace(ASK_RULES_TEXT, "Comment 'add me' to join the village with your first name overhead.")
    return text.replace(RULES_TEXT, "How it works: we bring the trouble, you decide what we do about it. The most liked comment gets built. "
                                    f"{join}(Rude or private stuff is skipped.)") \
               .replace(ADD_ME_PINNED, "Want your name in the village? Comment 'add me'." if own else "").strip()


def publish(niche: Niche, video: Path, script, caption: str, when: datetime | None) -> dict:
    """Posts to every free platform the niche lists. Instagram and Facebook post now
    (run the workflow at posting time) unless Zernio schedules them; YouTube schedules itself with publishAt."""
    results = {}
    title = script.title
    day = getattr(script, "topic", "") or ""
    if day.startswith("Day ") and not title.lower().startswith(day.lower()):
        title = f"{day}: {title}"  # the day count belongs on every episode; the writer leaves it out on purpose

    def meta(platform: str, own_api):
        if not zernio.enabled(niche):
            return own_api(niche, video, caption)
        from .voice import duration
        seconds = duration(video)
        made = zernio.post(niche, platform, video, title, f"{title}\n\n{_for_meta(niche, platform, caption)}", _for_meta(niche, platform, script.pinned_comment), when, seconds)
        if platform == "facebook":
            zernio.try_story(niche, made["post_id"], seconds)
        return made

    for platform, fn in (
        ("youtube", lambda: youtube(niche, video, f"{title[:90]} #shorts", caption, script.hashtags, when)),
        ("instagram", lambda: meta("instagram", instagram)),
        ("facebook", lambda: meta("facebook", facebook)),
    ):
        if platform not in niche.platforms:
            continue
        try:
            results[platform] = fn()
        except Exception as exc:  # one platform failing must not block the others
            results[platform] = {"error": str(exc)[:300]}
            print(f"::error::{platform} post failed: {str(exc)[:300]}", file=sys.stderr)  # shows on the run's page
    if "tiktok" in niche.platforms:
        results["tiktok"] = {"manual": True}
    return results
