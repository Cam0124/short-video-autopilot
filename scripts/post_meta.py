"""Posts an existing episode to Instagram and Facebook right away.

usage: post_meta.py <niche> VIDEO SCRIPT_JSON VIDEO_ID   (run by the Instagram and Facebook workflow, which has the key)"""
import dataclasses
import sys
from pathlib import Path

from autopilot import config, direct, island, publish, state, zernio

niche = config.load_niche(sys.argv[1])
if not zernio.enabled(niche):
    sys.exit("ZERNIO_API_KEY is not set")
video, vid = Path(sys.argv[2]), sys.argv[4]
script = island.WorldEpisode.model_validate_json(Path(sys.argv[3]).read_text())
entry = next(v for v in state.load(niche.slug)["videos"] if v["id"] == vid)
missing = [p for p in niche.zernio_accounts if p in zernio.PLATFORMS and p not in (entry.get("post_ids") or {})]
results = direct.publish(dataclasses.replace(niche, platforms=missing), video, script, publish.caption(script), None)
print(results)
done = {p: r["post_id"] for p, r in results.items() if r.get("post_id")}
state.set_status(niche.slug, vid, entry["status"], {"post_ids": {**(entry.get("post_ids") or {}), **done}})
if len(done) < len(missing):
    sys.exit(1)
