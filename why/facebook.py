"""The Why Department's own Facebook Page: python why/facebook.py check | followers | post <video> <episode.json> [publish time, UTC ISO] | now <post id> | hold <post id> | retry <post id> | status <post id>

It goes through the Facebook sign-in that Zernio already holds for the island's Page, because one connection can post to every
Page it was given (`pageId`), and a second connection would cost money. A video only goes out when the Page of this exact name
is found, so it can never land on the island's Page. The log is public: other Pages are counted, never named."""
import json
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


def post(page: str, video: Path, episode: dict, when: str = "") -> str:
    at = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(timezone.utc) if when else None
    if at and at <= datetime.now(timezone.utc):
        sys.exit("The publish time has passed. Nothing was posted.")
    text = episode["description"].replace("#shorts", "#reels")
    got = zernio.post(NICHE, "facebook", video, episode["title"], f"{episode['title']}\n\n{text}", "Got a question for the department? Ask it here.",
                      at, episode["total"], page=page)
    return got["post_id"]


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "hold":   # a post that is out already is refused by Zernio
        zernio._json(zernio._call(NICHE, "DELETE", f"/posts/{sys.argv[2]}"))
        print("Taken off the schedule.")
    elif action == "now":   # a scheduled post goes out right away
        zernio._json(zernio._call(NICHE, "PUT", f"/posts/{sys.argv[2]}", json={"publishNow": True}, timeout=600))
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
