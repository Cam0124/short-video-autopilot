"""Makes scheduled YouTube videos public right away.

usage: make_public.py <niche> VIDEO_ID [VIDEO_ID ...]   (run by the Make public workflow, which has the YouTube secrets)"""
import sys

import requests

from autopilot import config, direct

API = "https://www.googleapis.com/youtube/v3/videos"

niche = config.load_niche(sys.argv[1])
headers = {"Authorization": f"Bearer {direct._yt_token(niche)}"}
for vid in sys.argv[2:]:
    r = requests.get(API, params={"part": "status", "id": vid}, headers=headers, timeout=30)
    r.raise_for_status()
    status = r.json()["items"][0]["status"]
    status.pop("publishAt", None)
    status["privacyStatus"] = "public"
    keep = {k: status[k] for k in ("privacyStatus", "embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids") if k in status}
    u = requests.put(API, params={"part": "status"}, headers=headers, json={"id": vid, "status": keep}, timeout=30)
    print(f"{vid}: {u.status_code}" + ("" if u.ok else f" {u.text[:300]}"))
    u.raise_for_status()
