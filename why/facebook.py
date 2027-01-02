"""The Why Department's own Facebook Page: python why/facebook.py check | followers | post <video> <episode.json> [publish time, UTC ISO] | clean <post ids> | story <post ids> | now <post id> | hold <post id> | retry <post id> | status <post id>

It goes through the Facebook sign-in that Zernio already holds for the island's Page, because one connection can post to every
Page it was given (`pageId`), and a second connection would cost money. A video only goes out when the Page of this exact name
is found, so it can never land on the island's Page. The log is public: other Pages are counted, never named."""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from autopilot import zernio  # noqa: E402

NAME = "The Why Department"
NICHE = SimpleNamespace(slug="why-department", name=NAME, zernio_accounts={"facebook": "Youbuildthisisland"})  # whose sign-in it uses


def letters(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


def page_id() -> str:
    return the_page()["id"]


def followers() -> int:
    """How many people follow this Page. Its own connection in Zernio counts them once a day; without that, Facebook's count of fans."""
    own = [a for a in zernio.accounts(NICHE) if a["platform"] == "facebook" and letters(a.get("displayName") or "") == letters(NAME)]
    return max([int(a.get("followersCount") or 0) for a in own] + [int(the_page().get("fan_count") or 0)])


def the_page() -> dict:
    account = zernio.account_id(NICHE, "facebook")
    pages = zernio._json(zernio._call(NICHE, "GET", f"/accounts/{account}/facebook-page", params={"refresh": "true"})).get("pages", [])
    found = [p for p in pages if letters(p.get("name") or "") == letters(NAME)]
    if len(found) != 1:
        sys.exit(f"Zernio may use {len(pages)} Page(s), and {len(found)} of them is called {NAME}. Nothing was posted.")
    return found[0]


def facebook_text(text: str) -> str:
    """The caption for Facebook: without the line "Made with AI ...", which isn't wanted there. Facebook's own AI label stays on."""
    text = re.sub(r"(?im)^[^\n]*\bmade (with|by|using) ai\b[^\n]*$", "", text.replace("#shorts", "#reels"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def clean(pid: str) -> str:
    """Takes that line out of one scheduled post. Facebook refuses this for a Reel that is out: that one is edited by hand on the Page. Nothing else about the post changes."""
    read = lambda: zernio.read(NICHE, pid)
    old = read()
    text = facebook_text(old["content"])
    if text == old["content"]:
        return "nothing to take out"
    if old["status"] != "scheduled":
        return f"left alone, it is {old['status']}"
    zernio._json(zernio._call(NICHE, "PUT", f"/posts/{pid}", json={"content": text}))
    new = read()
    same = lambda p: (p["status"], p["scheduledFor"], [m.get("url") for m in p["mediaItems"]], [t.get("platformSpecificData") for t in p["platforms"]])
    if new["content"] != text or same(new) != same(old):
        raise SystemExit(f"{pid} changed in a way it should not have: look at it before it goes out")
    return f"taken out, still scheduled for {new['scheduledFor']}"


def post(page: str, video: Path, episode: dict, when: str = "") -> str:
    at = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(timezone.utc) if when else None
    if at and at <= datetime.now(timezone.utc):
        sys.exit("The publish time has passed. Nothing was posted.")
    text = facebook_text(episode["description"])
    got = zernio.post(NICHE, "facebook", video, episode["title"], f"{episode['title']}\n\n{text}", "Got a question for the department? Ask it here.",
                      at, episode["total"], page=page)
    return got["post_id"]


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "hold":   # a post that is out already is refused by Zernio
        story = zernio.story_of(NICHE, sys.argv[2])
        for pid in [sys.argv[2]] + ([story["_id"]] if story else []):
            zernio._json(zernio._call(NICHE, "DELETE", f"/posts/{pid}"))
        print("Taken off the schedule, and its story too." if story else "Taken off the schedule.")
    elif action == "story":
        for pid in sys.argv[2].split():
            sid = zernio.story(NICHE, pid)
            print(pid, "story", sid, zernio.status(NICHE, sid))
    elif action == "clean":
        for pid in sys.argv[2].split():
            print(pid, clean(pid))
    elif action == "now":   # a scheduled post goes out right away
        story = zernio.story_of(NICHE, sys.argv[2])
        for pid in [sys.argv[2]] + ([story["_id"]] if story else []):
            zernio._json(zernio._call(NICHE, "PUT", f"/posts/{pid}", json={"publishNow": True}, timeout=600))
        print(zernio.status(NICHE, sys.argv[2]))
    elif action == "followers":
        print("Followers on Facebook:", followers())
    elif action in ("retry", "status"):
        print(getattr(zernio, action)(NICHE, sys.argv[2]))
    else:
        page = page_id()
        print("Connected to the Facebook Page of The Why Department.")
        if action == "post":
            pid = post(page, Path(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text()), *sys.argv[4:5])
            print("Facebook post id:", pid, zernio.status(NICHE, pid))
            zernio.try_story(NICHE, pid, json.loads(Path(sys.argv[3]).read_text())["total"])
