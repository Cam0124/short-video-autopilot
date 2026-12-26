"""Reads comments across platforms through Upload-Post and replies to them.

Replies are capped per video and per run, written one by one for the comment
in front of them, and never repeated, to stay inside platform spam rules.
"""
from __future__ import annotations

import requests

from . import llm, state
from .config import Niche, env

BASE = "https://api.upload-post.com/api/uploadposts"
MAX_REPLIES_PER_VIDEO = 8


def _headers() -> dict:
    return {"Authorization": f"Apikey {env('UPLOAD_POST_API_KEY')}"}


def post_ids(video: dict) -> dict[str, str]:
    """platform -> post id, looked up once from the upload status and cached in state."""
    if video.get("post_ids") or not env("UPLOAD_POST_API_KEY"):
        return video.get("post_ids") or {}
    params = {"job_id": video["job_id"]} if video.get("job_id") else {"request_id": video.get("request_id")}
    if not any(params.values()) or not env("UPLOAD_POST_API_KEY"):
        return {}
    try:
        r = requests.get(f"{BASE}/status", headers=_headers(), params=params, timeout=30)
        r.raise_for_status()
        out = {}
        for res in r.json().get("results", []):
            pid = res.get("platform_post_id") or res.get("post_id") or res.get("post_url")
            if res.get("success") and pid:
                out[res["platform"]] = pid
        return out
    except Exception as exc:
        print(f"[engage] status lookup failed: {exc}")
        return {}


def _likes(c: dict) -> int:
    for k in ("like_count", "likes", "likeCount", "digg_count", "favorite_count"):
        v = c.get(k)
        if isinstance(v, int):
            return v
        if isinstance(v, dict) and isinstance(v.get("summary", {}).get("total_count"), int):
            return v["summary"]["total_count"]
    return 0


def _text(c: dict) -> str:
    for k in ("text", "message", "textDisplay", "textOriginal", "content", "body"):
        if isinstance(c.get(k), str):
            return c[k]
    return ""


def comments(niche: Niche, video: dict, limit: int = 50) -> list[dict]:
    """All top-level comments on one video across platforms, most-liked first."""
    if not env("UPLOAD_POST_API_KEY"):
        from . import direct, zernio
        found = []
        for platform, pid in (video.get("post_ids") or {}).items():
            if platform == "youtube":
                found += direct.youtube_comments(niche, pid)
            elif platform in ("instagram", "facebook") and zernio.enabled(niche):
                found += zernio.comments(niche, platform, pid)
            elif platform in ("instagram", "facebook"):
                found += direct.meta_comments(niche, platform, pid)
        return sorted(found, key=lambda c: c["likes"], reverse=True)
    found = []
    for platform, pid in post_ids(video).items():
        try:
            r = requests.get(f"{BASE}/comments", headers=_headers(), timeout=30,
                             params={"platform": platform, "user": niche.upload_post_profile, "post_id": pid, "limit": limit})
            r.raise_for_status()
            for c in r.json().get("comments", []):
                text = _text(c).strip()
                if text:
                    found.append({"platform": platform, "post_id": pid, "id": str(c.get("id") or c.get("comment_id") or ""),
                                  "text": text[:500], "likes": _likes(c)})
        except Exception as exc:
            print(f"[engage] {platform} comments failed: {exc}")
    return sorted(found, key=lambda c: c["likes"], reverse=True)


def reply(niche: Niche, c: dict, message: str) -> bool:
    if not env("UPLOAD_POST_API_KEY"):
        from . import direct, zernio
        if c["platform"] == "youtube":
            return direct.youtube_reply(niche, c["id"], message)
        if zernio.enabled(niche):
            return zernio.reply(niche, c, message)
        return direct.meta_reply(niche, c["platform"], c["id"], message)
    body = {"platform": c["platform"], "user": niche.upload_post_profile, "comment_id": c["id"],
            "post_id": c["post_id"], "message": message}
    try:
        r = requests.post(f"{BASE}/comments/create", headers=_headers(), json=body, timeout=30)
        r.raise_for_status()
        return True
    except Exception as exc:
        print(f"[engage] reply failed on {c['platform']}: {exc}")
        return False


def draft_replies(niche: Niche, title: str, items: list[dict]) -> dict[str, str]:
    """Claude picks the comments worth answering and writes a short, specific reply to each."""
    listing = "\n".join(f"[{i}] {c['text']}" for i, c in enumerate(items))
    system = (
            f"You run the comment section for the channel '{niche.name}' ({niche.description}). Tone: {niche.tone}.\n"
            f"Pick at most {MAX_REPLIES_PER_VIDEO} comments worth replying to: real questions, corrections, good jokes, "
            "and suggestions. Skip spam, hate, self-promotion and anything you can't answer accurately. "
            "Each reply is under 25 words, specific to that comment, friendly, and never copy-pasted between comments. "
            "No links, no asking people to follow. Return only JSON: {\"replies\": {\"<index>\": \"<reply>\"}}"
    )
    try:
        data = llm.text_json(system, f"Video: {title}\n\nComments:\n{listing}")
        return {items[int(k)]["id"]: v for k, v in data.get("replies", {}).items() if int(k) < len(items)}
    except Exception:
        print("[engage] could not parse replies")
        return {}


def _waiting(niche: Niche, video: dict) -> list[dict]:
    """New comments on this video that could get a reply, or none if it already has enough replies."""
    done = set(video.get("replied", []))
    if video.get("status") not in ("scheduled", "posted") or len(done) >= MAX_REPLIES_PER_VIDEO:
        return []
    return [c for c in comments(niche, video) if c["id"] and c["id"] not in done and not c.get("own")][:40]


def draft_all(niche: Niche, videos: list[dict], days: int = 3) -> dict[str, str]:
    """Replies for every recent video, {comment id: reply}, for reply_round to send later."""
    out = {}
    for video in videos[-days * 2:]:
        fresh = _waiting(niche, video)
        if fresh:
            out |= draft_replies(niche, video["title"], fresh)
    return out


def reply_round(niche: Niche, days: int = 3, drafts: dict[str, str] | None = None) -> int:
    """Answer new comments on this niche's recent videos, with ready drafts if given. Returns replies sent."""
    st = state.load(niche.slug)
    sent = 0
    for video in st["videos"][-days * 2:]:
        if video.get("status") not in ("scheduled", "posted"):
            continue
        video["post_ids"] = post_ids(video)
        done = set(video.get("replied", []))
        fresh = _waiting(niche, video)
        if not fresh:
            continue
        ready = draft_replies(niche, video["title"], fresh) if drafts is None else \
            {c["id"]: drafts[c["id"]] for c in fresh if c["id"] in drafts}
        for cid, msg in ready.items():
            if len(done) >= MAX_REPLIES_PER_VIDEO:
                break
            c = next(c for c in fresh if c["id"] == cid)
            if reply(niche, c, msg):
                done.add(cid)
                sent += 1
        video["replied"] = sorted(done)
    state.save(niche.slug, st)
    return sent
