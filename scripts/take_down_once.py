"""One use only: takes the Day 10 reel of the YouTube island off the Facebook Page, before the Facebook island starts there."""
import sys

from autopilot import zernio
from autopilot.config import load_niche

POST, REEL = "6b2f423d1ba2647325156634", "facebook.com/reel/1057726760729908"
niche = load_niche("tiny-island")
post = zernio._json(zernio._call(niche, "GET", f"/posts/{POST}"))
post = post.get("post", post)
where = [(t.get("platform"), t.get("status"), t.get("platformPostUrl") or "") for t in post["platforms"]]
print("before:", post.get("status"), where)
if len(where) != 1 or where[0][0] != "facebook" or REEL not in where[0][2]:
    sys.exit("that is not the reel: nothing removed")
r = zernio._call(niche, "POST", f"/posts/{POST}/unpublish", json={"platform": "facebook"})
print("answer:", r.status_code, {k: v for k, v in r.json().items() if k in ("success", "message", "error", "code")})
print("after:", zernio.status(niche, POST))
sys.exit(not r.ok)
