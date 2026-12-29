"""Instagram and Facebook through Zernio (https://docs.zernio.com), free for two connected accounts.

Used instead of Meta's own API, which needs a developer account behind an SMS check that never arrived.
Secret: ZERNIO_API_KEY. The niche yaml names the account to use per platform (`zernio_accounts`), so an
episode can never land on a personal account that happens to be connected too.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime
from pathlib import Path

import requests

from .config import Niche, never_named, niche_env

API = "https://zernio.com/api/v1"
PLATFORMS = ("instagram", "facebook")
REEL_SECONDS = 90  # Facebook's limit for a Reel; anything longer goes out as a normal Page video


def enabled(niche: Niche) -> bool:
    return bool(niche_env("ZERNIO_API_KEY", niche))


def _call(niche: Niche, method: str, path: str, timeout: int = 60, **kw) -> requests.Response:
    headers = {"Authorization": f"Bearer {niche_env('ZERNIO_API_KEY', niche)}", **kw.pop("headers", {})}
    return requests.request(method, f"{API}{path}", headers=headers, timeout=timeout, **kw)


def _json(r: requests.Response) -> dict:
    if not r.ok:
        raise RuntimeError(f"Zernio error {r.status_code}: {r.text[:250]}")
    return r.json()


def accounts(niche: Niche) -> list[dict]:
    return [a for a in _json(_call(niche, "GET", "/accounts")).get("accounts", []) if a.get("platform") in PLATFORMS]


def _plain(name: str) -> str:
    return name.lstrip("@").strip().lower()


def shown(niche: Niche, a: dict) -> str:
    """One line on a connected account for the run log. The log is public, so a name that isn't the channel's own stays out of it."""
    letters = lambda t: "".join(c for c in t.lower() if c.isalnum())
    known = {letters(niche.name)} | {letters(n) for n in niche.zernio_accounts.values()}
    names = [f"{k}={a.get(k)!r}" if letters(a.get(k) or "") in known else f"{k}=(another name, ends {str(a.get(k) or '')[-3:]!r})" if (a.get(k) or "").isdigit() else f"{k}=(another name)" for k in ("username", "displayName")]
    return f"{a['platform']}: {' '.join(names)} id=..{str(a['_id'])[-6:]} active={a.get('isActive')}"


def account_id(niche: Niche, platform: str) -> str:
    """The id of the connected account that the niche names for this platform."""
    want = niche.zernio_accounts.get(platform)
    if not want:
        raise RuntimeError(f"zernio_accounts in the niche file names no {platform} account")
    found = [a for a in accounts(niche) if a["platform"] == platform]
    for a in found:
        if _plain(want) in (_plain(a.get("username") or ""), _plain(a.get("displayName") or "")):
            if a.get("isActive") is False:
                raise RuntimeError(f"{platform} account {want} needs to be reconnected in Zernio")
            return a["_id"]
    raise RuntimeError(f"{platform} account {want!r} isn't connected in Zernio")


def _upload(niche: Niche, video: Path) -> str:
    slot = _json(_call(niche, "POST", "/media/presign",
                       json={"filename": video.name, "contentType": "video/mp4", "size": video.stat().st_size}))
    with video.open("rb") as fh:
        r = requests.put(slot["uploadUrl"], data=fh, headers={"Content-Type": "video/mp4"}, timeout=900)
    r.raise_for_status()
    return slot["publicUrl"]


def post(niche: Niche, platform: str, video: Path, title: str, caption: str, first_comment: str,
         when: datetime | None, seconds: float) -> dict:
    """One post per platform, so a problem on one never holds up the other and each has its own comments."""
    account = account_id(niche, platform)
    options = {"firstComment": first_comment, "isAiGenerated": True}
    if platform == "facebook" and seconds <= REEL_SECONDS:
        options |= {"contentType": "reel", "title": title[:100]}
    body = {"content": caption[:2200], "mediaItems": [{"type": "video", "url": _upload(niche, video)}],
            "platforms": [{"platform": platform, "accountId": account, "platformSpecificData": options}]}
    if when:
        body["scheduledFor"] = when.isoformat(timespec="seconds")
    else:
        body["publishNow"] = True
    # the same episode sent twice within a day (a restarted run) returns the first post instead of making a second
    key = hashlib.sha256(f"{niche.slug}|{platform}|{title}".encode()).hexdigest()
    r = _call(niche, "POST", "/posts", json=body, headers={"Idempotency-Key": key}, timeout=600)
    if r.status_code == 409 and "existingPostId" in r.text:
        got = r.json()
        return {"platform": platform, "post_id": got.get("existingPostId") or got["details"]["existingPostId"]}
    made = _json(r)["post"]
    if made.get("status") in ("failed", "partial"):
        raise RuntimeError(f"Zernio could not post to {platform}: {str(made.get('platforms'))[:250]}")
    return {"platform": platform, "post_id": made["_id"], "publish_at": body.get("scheduledFor")}


def status(niche: Niche, post_id: str) -> str:
    """Whether a post really went out, with its link. A scheduled post can still fail at its posting time."""
    p = _json(_call(niche, "GET", f"/posts/{post_id}"))
    p = p.get("post", p)
    return f"{p.get('status')} " + " ".join(
        f"{t.get('status')} {t.get('platformPostUrl') or ''} {t.get('errorMessage') or t.get('error') or ''}".strip() for t in p.get("platforms", []))


def retry(niche: Niche, post_id: str) -> str:
    """Sends a post that failed at its posting time once more, for example after its account was reconnected."""
    now = status(niche, post_id)
    if now.split()[0] not in ("failed", "partial"):
        return f"nothing to retry: {now}"
    r = _call(niche, "POST", f"/posts/{post_id}/retry", timeout=600)
    if r.status_code != 207:  # 207: it ran and did not fully work, which the status below explains
        _json(r)
    return status(niche, post_id)


def comments(niche: Niche, platform: str, post_id: str) -> list[dict]:
    try:
        r = _call(niche, "GET", f"/inbox/comments/{post_id}", params={"accountId": account_id(niche, platform), "limit": 100})
        found = _json(r).get("comments", [])
    except Exception as exc:
        print(f"[zernio] {platform} comments failed: {exc}")
        return []
    out, ours = [], _plain(niche.zernio_accounts[platform])
    for c in found:
        who = c.get("from") or {}
        name = who.get("username") or who.get("name") or ""
        hidden = never_named(niche, name, who.get("name"))  # checked on the full name, before it is cut
        if platform == "facebook":
            name = name.split()[0] if name.split() else ""  # Facebook gives real full names: show only the first one
        ident = who.get("id") or who.get("username")
        out.append({"platform": platform, "post_id": post_id, "id": c["id"], "user": "" if hidden else name,
                    "user_id": f"{platform}:{ident}" if ident and not hidden else "", "own": bool(who.get("isOwner")) or ours in (_plain(who.get("username") or ""), _plain(who.get("name") or "")),
                    "text": c.get("message") or "", "likes": c.get("likeCount") or 0})
    return out


def reply(niche: Niche, c: dict, message: str) -> bool:
    try:
        _json(_call(niche, "POST", f"/inbox/comments/{c['post_id']}", headers={"Idempotency-Key": f"reply-{c['id']}"},
                    json={"accountId": account_id(niche, c["platform"]), "commentId": c["id"], "message": message}))
        return True
    except Exception as exc:
        print(f"[zernio] reply failed on {c['platform']}: {exc}")
        return False


def followers(niche: Niche, platforms: list[str]) -> int:
    ids = [account_id(niche, p) for p in PLATFORMS if p in platforms and p in niche.platforms]
    if not ids:
        return 0
    got = _json(_call(niche, "GET", "/accounts/follower-stats", params={"accountIds": ",".join(ids)}))
    return sum(int(a.get("currentFollowers") or 0) for a in got.get("accounts", []))


if __name__ == "__main__":  # python -m autopilot.zernio <niche>: what is connected and how the latest posts went, without posting anything
    import sys                 # with "retry <post id>" behind it: sends that failed post again first

    from . import state
    from .config import load_niche
    n = load_niche(sys.argv[1])
    if not enabled(n):
        sys.exit("ZERNIO_API_KEY is not set")
    if sys.argv[2:3] == ["retry"]:
        print("retry:", got := retry(n, sys.argv[3]))
        if got.startswith(("failed", "partial")):
            sys.exit(1)
    for a in accounts(n):
        print(shown(n, a))
        if "another name" not in shown(n, a):  # the channel's own page is public anyway: print what tells two pages of the same name apart
            print("  page:", " ".join(f"{k}={v}" for k, v in sorted(a.items()) if isinstance(v, str) and re.search(r"platform.*id|url|connected|created", k, re.I) and "token" not in k.lower() and "picture" not in k.lower()))
        try:
            got = _json(_call(n, "GET", "/accounts/follower-stats", params={"accountIds": a["_id"]})).get("accounts", [])
            print(f"  followers: {[x.get('currentFollowers') for x in got]}")
        except Exception as exc:
            print(f"  followers: {str(exc)[:200]}")
    for v in state.load(n.slug)["videos"][-6:]:
        for platform in PLATFORMS:
            if pid := (v.get("post_ids") or {}).get(platform):
                print(f"{v['topic']} {platform} {pid}: {status(n, pid)}; {len(got := comments(n, platform, pid))} comments, {sum(c['own'] for c in got)} of them ours")
