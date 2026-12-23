"""Puts "Day N: " in front of the YouTube titles of episodes posted without it.

usage: retitle.py <niche> VIDEO_ID=N [VIDEO_ID=N ...]   (run by the Retitle workflow, which has the YouTube secrets)"""
import sys

import requests

from autopilot import config, direct

API = "https://www.googleapis.com/youtube/v3/videos"

niche = config.load_niche(sys.argv[1])
headers = {"Authorization": f"Bearer {direct._yt_token(niche)}"}
for pair in sys.argv[2:]:
    vid, n = pair.split("=")
    r = requests.get(API, params={"part": "snippet", "id": vid}, headers=headers, timeout=30)
    r.raise_for_status()
    snippet = r.json()["items"][0]["snippet"]
    day = f"Day {n}"
    if snippet["title"].lower().startswith(day.lower()):
        print(f"{vid}: already '{snippet['title']}'")
        continue
    snippet["title"] = f"{day}: {snippet['title']}"[:100]
    keep = {k: snippet[k] for k in ("title", "description", "categoryId", "tags", "defaultLanguage") if k in snippet}
    u = requests.put(API, params={"part": "snippet"}, headers=headers, json={"id": vid, "snippet": keep}, timeout=30)
    print(f"{vid}: {u.status_code} '{snippet['title']}'" + ("" if u.ok else f" {u.text[:300]}"))
    u.raise_for_status()
