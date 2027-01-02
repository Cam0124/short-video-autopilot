"""The Why Department's own YouTube access: python why/youtube.py check | page | post <video> <episode.json> [publish time, UTC ISO] | hold <video id>

It only ever reads YT_REFRESH_TOKEN_WHY, and every action first checks that the token opens The Why Department, so nothing
here can touch the island channel."""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

NAME = "the why department"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
ART = Path(__file__).resolve().parent / "channel"
KEYWORDS = '"the why department" explainer "what if" "how things work" science "3d animation" shorts'


def headers() -> dict:
    missing = [k for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN_WHY") if not os.environ.get(k)]
    if missing:
        sys.exit(f"Not connected yet, missing: {', '.join(missing)}")
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN_WHY"], "grant_type": "refresh_token"})
    if not r.ok:
        sys.exit(f"Google refused the token: {r.json().get('error')}")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def own_channel(auth: dict) -> dict:
    """The channel behind the token, or stop if it is any other one."""
    r = requests.get(f"{API}/channels", params={"part": "snippet,brandingSettings", "mine": "true"}, headers=auth, timeout=30)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        sys.exit("The token opens no channel at all. Nothing was changed.")
    title, handle = (items[0]["snippet"].get(k, "").strip().lower() for k in ("title", "customUrl"))
    if len(items) != 1 or title != NAME or "island" in handle:   # which one it is stays out of the log, which is public
        sys.exit("The token opens a different channel. Nothing was changed.")
    print("Handle:", handle if handle.startswith("@thewhydep") else "not set yet" if not handle else "something else")
    return items[0]


def page(auth: dict, channel: dict) -> None:
    about = (ART / "about.txt").read_text(encoding="utf-8").strip()
    b = requests.post(f"{UPLOAD}/channelBanners/insert", params={"uploadType": "media"}, timeout=120,
                      headers={**auth, "Content-Type": "image/jpeg"}, data=(ART / "banner.jpg").read_bytes())
    b.raise_for_status()
    # YouTube replaces the whole branding section, so what is already there goes back with it
    new = {k: dict(v) for k, v in channel["brandingSettings"].items() if k in ("channel", "image")}
    new.setdefault("channel", {}).update(description=about, keywords=KEYWORDS)
    new.setdefault("image", {})["bannerExternalUrl"] = b.json()["url"]
    u = requests.put(f"{API}/channels", params={"part": "brandingSettings"}, headers=auth, timeout=30,
                     json={"id": channel["id"], "brandingSettings": new})
    u.raise_for_status()
    print("Banner and bio are set.")


def post(auth: dict, video: Path, episode: dict, when: str = "") -> str:
    """Uploads as private unless a time is given; then YouTube makes it public at that time."""
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}
    if when:
        at = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(timezone.utc)
        if at <= datetime.now(timezone.utc):
            sys.exit("The publish time has passed. Nothing was uploaded.")
        status["publishAt"] = at.strftime("%Y-%m-%dT%H:%M:%SZ")
    meta = {"snippet": {"title": episode["title"][:100], "description": episode["description"][:4900],
                        "tags": episode.get("tags", [])[:15], "categoryId": "27"}, "status": status}
    r = requests.post(f"{UPLOAD}/videos", params={"uploadType": "resumable", "part": "snippet,status"}, timeout=60, json=meta,
                      headers={**auth, "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(video.stat().st_size)})
    if not r.ok:   # say YouTube's own reason, such as uploadLimitExceeded (too many uploads in 24 hours)
        sys.exit(f"YouTube said no ({r.status_code}): {r.text[:600]}")
    with video.open("rb") as fh:
        up = requests.put(r.headers["Location"], headers={"Content-Type": "video/mp4"}, data=fh, timeout=900)
    up.raise_for_status()
    print(f"Uploaded: https://youtu.be/{up.json()['id']}", "public at " + status["publishAt"] if when else "(private)")
    return up.json()["id"]


def hold(auth: dict, video: str) -> None:
    """Takes a video off the schedule: it stays uploaded, but private."""
    get = lambda: requests.get(f"{API}/videos", params={"part": "status", "id": video}, headers=auth, timeout=30).json().get("items", [])
    found = get()
    if not found:
        sys.exit("No such video on this channel.")
    if found[0]["status"]["privacyStatus"] == "public":
        sys.exit("That video is already public. Nothing was changed.")
    keep = {k: found[0]["status"][k] for k in ("selfDeclaredMadeForKids", "containsSyntheticMedia", "embeddable", "license") if k in found[0]["status"]}
    for blank in ({}, {"publishAt": None}):   # leaving the time out should clear it; if not, blank it in so many words
        r = requests.put(f"{API}/videos", params={"part": "status"}, headers=auth, timeout=30,
                         json={"id": video, "status": {**keep, **blank, "privacyStatus": "private"}})
        r.raise_for_status()
        for wait in (0, 5, 10):   # YouTube can take a moment to show it
            time.sleep(wait)
            now = get()[0]["status"]
            if now["privacyStatus"] == "private" and not now.get("publishAt"):
                break
        else:
            continue
        break
    else:
        sys.exit(f"It is still scheduled for {now.get('publishAt')}.")
    print(f"{video} is private and off the schedule.")


if __name__ == "__main__":
    action = sys.argv[1]
    auth = headers()
    channel = own_channel(auth)
    print("Connected to The Why Department.")
    if action == "page":
        page(auth, channel)
    elif action == "post":
        post(auth, Path(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text()), *sys.argv[4:5])
    elif action == "hold":
        hold(auth, sys.argv[2])
