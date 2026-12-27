"""Schedules a finished video on every platform through Upload-Post."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from .config import Niche, env

API = "https://api.upload-post.com/api/upload"


LATE = timedelta(hours=2)  # an episode that missed its slot by less than this still goes out, instead of taking the next one's place


def next_slot(niche: Niche, taken: list[str] | None = None, late: bool = False) -> datetime:
    """The next posting time from the niche's daily slots that isn't already used. With late=True, a slot just missed counts too:
    then the episode goes out in 20 minutes."""
    tz = ZoneInfo(niche.timezone)
    if late:
        soon = datetime.now(tz) + timedelta(minutes=20)
        for hhmm in niche.posting_times:
            h, m = map(int, hhmm.split(":"))
            slot = soon.replace(hour=h, minute=m, second=0, microsecond=0)
            if soon - LATE < slot <= soon and slot.isoformat() not in (taken or []):
                return soon.replace(second=0, microsecond=0)
    now = datetime.now(tz) + timedelta(minutes=20)
    taken = set(taken or [])
    for day in range(0, 7):
        for hhmm in sorted(niche.posting_times):
            h, m = map(int, hhmm.split(":"))
            slot = (now + timedelta(days=day)).replace(hour=h, minute=m, second=0, microsecond=0)
            if slot > now and slot.isoformat() not in taken:
                return slot
    return now


def caption(script) -> str:
    tags = " ".join("#" + t.lstrip("#").replace(" ", "") for t in script.hashtags)
    return f"{script.description}\n\n{tags}".strip()


def publish(niche: Niche, script, video: Path, when: datetime | None, dry_run: bool = False) -> dict:
    """Upload-Post when its key is set, otherwise the free direct APIs (YouTube schedules with publishAt; Instagram posts now)."""
    if dry_run:
        print(f"[publish] dry run: would post '{script.title}' to {niche.platforms}")
        return {"dry_run": True}
    if not env("UPLOAD_POST_API_KEY"):
        from . import direct
        return {"mode": "direct", "results": direct.publish(niche, video, script, caption(script), when)}
    return _upload_post(niche, script, video, when)


def _upload_post(niche: Niche, script, video: Path, when: datetime | None) -> dict:
    title = script.title[:100]
    text = caption(script)
    fields: list[tuple[str, str]] = [
        ("user", niche.upload_post_profile),
        ("title", title),
        ("description", text),
        ("first_comment", script.pinned_comment),
        # AI disclosure on every platform that supports it
        ("is_ai_generated", "true"),
        ("is_aigc", "true"),
        ("tiktok_is_ai_generated", "true"),
        ("facebook_is_ai_generated", "true"),
        ("containsSyntheticMedia", "true"),
        ("made_with_ai", "true"),
        # per-platform text
        ("tiktok_title", text[:2200]),
        ("youtube_title", f"{title[:90]} #shorts"),
        ("youtube_description", text),
        ("instagram_description", text),
        ("facebook_description", text),
        ("x_title", f"{title}\n\n{script.pinned_comment}"[:280]),
        ("media_type", "REELS"),
        ("privacy_level", "PUBLIC_TO_EVERYONE"),
        ("privacyStatus", "public"),
        ("selfDeclaredMadeForKids", "false"),
        ("request_id", str(uuid.uuid4())),
        ("async_upload", "true"),
    ]
    for p in niche.platforms:
        fields.append(("platform[]", p))
    if when:
        fields += [("scheduled_date", when.replace(tzinfo=None).isoformat(timespec="seconds")), ("timezone", niche.timezone)]

    with video.open("rb") as fh:
        r = requests.post(
            API,
            headers={"Authorization": f"Apikey {env('UPLOAD_POST_API_KEY')}"},
            data=fields,
            files={"video": (video.name, fh, "video/mp4")},
            timeout=600,
        )
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:500]}
    if r.status_code >= 400:
        raise RuntimeError(f"Upload-Post error {r.status_code}: {body}")
    body["mode"] = "upload_post"
    body.setdefault("request_id", dict(fields)["request_id"])
    return body
