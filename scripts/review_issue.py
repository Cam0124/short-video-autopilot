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
    "- `/approve` to post it (right away on the free setup; next posting slot with Upload-Post)",
    "- `/now` to post it right away",
    "- `/skip` to drop it",
    "",
    "### Script",
]
if script.get("question"):
    lines.insert(1, f"Counter: **{script['counter']}** | Question: **{script['question']}**")
elif script.get("choice_a"):
    lines.insert(1, f"Counter: **{script['counter']}** | Choice: **A: {script['choice_a']}** or **B: {script['choice_b']}**")
for i, s in enumerate(script["scenes"], 1):
    how = s.get("visual") or " ".join(x for x in (s.get("shot"), s.get("event") if s.get("event") not in (None, "none") else "") if x)
    lines.append(f"{i}. {s['narration']}  _[{how}]_")
lines += ["", f"**Caption:** {script['description']}", f"**Pinned comment:** {script['pinned_comment']}"]
if meta.get("fact_check_notes"):
    lines += ["", f"> Check before approving: {meta['fact_check_notes']}"]
if meta.get("sources"):
    lines += ["", "**Sources:** " + ", ".join(meta["sources"])]
lines += ["", f"<!-- autopilot:tag={tag},niche={meta['niche']},id={meta['id']} -->"]
print("\n".join(lines))
