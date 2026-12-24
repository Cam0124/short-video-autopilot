"""Puts the bio, search keywords and banner from assets/channel/ on the YouTube channel.

usage: channel_page.py <niche>   (run by the Channel page workflow, which has the YouTube secrets)

The profile picture is not here: YouTube only lets it be changed by hand, in the app or in Studio."""
import json
import sys
from pathlib import Path

import requests

from autopilot import config, direct

API = "https://www.googleapis.com/youtube/v3/channels"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/channelBanners/insert"
ART = Path(__file__).resolve().parent.parent / "assets" / "channel"
KEYWORDS = ('"you build this island" "comments decide" "top comment gets built" "subscribers join the village" '
            '"floating island" "island building" "story series" shorts Pip')


def merged(branding: dict, about: str, banner_url: str) -> dict:
    """YouTube replaces the whole branding section, so everything already set there is sent back with it."""
    new = {k: dict(v) for k, v in branding.items() if k in ("channel", "image")}
    new.setdefault("channel", {}).update(description=about, keywords=KEYWORDS)
    new.setdefault("image", {})["bannerExternalUrl"] = banner_url
    return new


def main(slug: str) -> None:
    about = (ART / "about.txt").read_text(encoding="utf-8").strip()
    assert len(about) <= 1000, f"the bio is {len(about)} characters, YouTube allows 1000"
    headers = {"Authorization": f"Bearer {direct._yt_token(config.load_niche(slug))}"}

    r = requests.get(API, params={"part": "brandingSettings", "mine": "true"}, headers=headers, timeout=30)
    r.raise_for_status()
    channel = r.json()["items"][0]
    print("before:", json.dumps(channel["brandingSettings"], ensure_ascii=False))

    b = requests.post(UPLOAD, params={"uploadType": "media"}, headers={**headers, "Content-Type": "image/jpeg"},
                      data=(ART / "banner.jpg").read_bytes(), timeout=120)
    print("banner upload:", b.status_code, "" if b.ok else b.text[:500])
    b.raise_for_status()

    body = {"id": channel["id"], "brandingSettings": merged(channel["brandingSettings"], about, b.json()["url"])}
    u = requests.put(API, params={"part": "brandingSettings"}, headers=headers, json=body, timeout=30)
    print("channel update:", u.status_code, "" if u.ok else u.text[:500])
    u.raise_for_status()
    print("after:", json.dumps(u.json()["brandingSettings"], ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
