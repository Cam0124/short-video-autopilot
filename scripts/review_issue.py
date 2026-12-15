"""Writes the body of a review issue from a video's meta.json."""
import json
import sys
from pathlib import Path

meta = json.loads(Path(sys.argv[1]).read_text())
tag = sys.argv[2]
script = json.loads(Path(meta["script"]).read_text())
lines = [
    f"**{meta['title']}** ({meta['seconds']}s)",
    "",
    f"Watch: the `final.mp4` file on the [{tag} release](../releases/tag/{tag})",
    "",
    "Reply with one of:",
    "- `/approve` to schedule it in the next posting slot",
    "- `/now` to post it right away",
    "- `/skip` to drop it",
    "",
    "### Script",
]
for i, s in enumerate(script["scenes"], 1):
    lines.append(f"{i}. {s['narration']}  _[{s['visual']}]_")
lines += ["", f"**Caption:** {script['description']}", f"**Pinned comment:** {script['pinned_comment']}"]
if meta.get("fact_check_notes"):
    lines += ["", f"> Check before approving: {meta['fact_check_notes']}"]
if meta.get("sources"):
    lines += ["", "**Sources:** " + ", ".join(meta["sources"])]
lines += ["", f"<!-- autopilot:tag={tag},niche={meta['niche']},id={meta['id']} -->"]
print("\n".join(lines))
