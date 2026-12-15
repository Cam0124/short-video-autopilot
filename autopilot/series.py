"""'Comments decide' story series: every episode ends on an A/B choice and the
next episode opens with what the comments picked."""
from __future__ import annotations

import re
from datetime import date

from pydantic import BaseModel, Field

from . import engage, llm, state
from .config import Niche
from .script import Scene

class Episode(BaseModel):
    scenes: list[Scene]
    title: str = Field(description="Post title, e.g. 'Part 4: ...', max 80 characters")
    description: str = Field(description="Caption: one line plus 'Comment A or B'")
    hashtags: list[str]
    pinned_comment: str = Field(description="Restates the choice: 'A: ... or B: ...? Most liked answer decides part N+1'")
    counter: str = Field(description="The on-screen counter after this episode, e.g. 'HOUR 18 / 72' or '$1,240'")
    choice_a: str = Field(description="Option A, max 5 words")
    choice_b: str = Field(description="Option B, max 5 words")
    summary: str = Field(description="Two sentences: what happened this episode, for continuity")
    sources: list[str] = Field(default_factory=list)
    fact_check_notes: str = ""
    topic: str = ""


SYSTEM = """You write a serialized "comments decide" story for vertical video (TikTok, Reels, Shorts).

Series bible:
{bible}

Visual style for every image: {style}

Rules:
- 150 to 190 spoken words (about 65 seconds). Never under 150: TikTok only pays for 60s+.
- Open by stating the result of the vote in the first line ("You chose B." plus the real vote split if one is given; never invent numbers).
- If a commenter's idea is given, work it in and credit them as "one of you said...", without usernames.
- Move the story forward with real consequences. Keep the counter honest and changing.
- Build to a cliffhanger, then end on a clear choice: "Comment A to <option A>, or B to <option B>." Both options must be tempting.
- 7 to 10 scenes, all visual "image" except an optional "card" for a big stat or reveal. Every image prompt describes the hero exactly as the bible does, so they look the same in every scene. No text in images.
- Speak to the viewer as "you" when the bible says the viewer is the hero.
- No gore, no real people, nothing sexual, no self-harm, no real brands.
"""


def _tally(comments: list[dict]) -> tuple[int, int]:
    a = b = 0
    for c in comments:
        t = c["text"].strip().lower()
        weight = 1 + min(c["likes"], 50)
        if re.match(r"^(option\s*)?a\b", t) or re.search(r"\bteam\s*a\b|\bchoose\s*a\b|\bpick\s*a\b", t):
            a += weight
        elif re.match(r"^(option\s*)?b\b", t) or re.search(r"\bteam\s*b\b|\bchoose\s*b\b|\bpick\s*b\b", t):
            b += weight
    return a, b


def _series_state(niche: Niche) -> dict:
    st = state.load(niche.slug)
    return st.setdefault("series", {"episode": 0, "story": [], "choice": None, "counter": niche.series.get("counter_start", "")})


def write_episode(niche: Niche) -> tuple[Episode, dict]:
    st = state.load(niche.slug)
    ser = st.get("series") or {"episode": 0, "story": [], "choice": None, "counter": niche.series.get("counter_start", "")}
    number = ser["episode"] + 1

    vote_note = "This is part 1. Open with a hook that sets up the premise in one line."
    if ser.get("choice"):
        last = next((v for v in reversed(st["videos"]) if v.get("status") in ("scheduled", "posted")), None)
        coms = engage.comments(niche, last) if last else []
        a, b = _tally(coms)
        ca, cb = ser["choice"]
        if a + b > 0:
            winner = "A" if a >= b else "B"
            pct = round(100 * max(a, b) / (a + b))
            vote_note = f"Last episode's choice was A: {ca} or B: {cb}. The comments picked {winner} ({pct}% of votes)."
        else:
            winner = "A" if number % 2 else "B"
            vote_note = f"Last episode's choice was A: {ca} or B: {cb}. Comments were split, so go with {winner} and say it was close."
        ideas = [c["text"] for c in coms[:8] if len(c["text"]) > 12]
        if ideas:
            vote_note += "\nTop comments (use one good idea if it fits):\n" + "\n".join(f"- {t}" for t in ideas)

    story = "\n".join(f"Part {i+1}: {s}" for i, s in enumerate(ser["story"][-12:])) or "(nothing yet)"
    ep = llm.structured(
        SYSTEM.format(bible=niche.series.get("bible", niche.description), style=niche.visual_style),
        f"Today is {date.today().isoformat()}. Write part {number}.\n\nStory so far:\n{story}\n\n"
        f"Counter before this part: {ser.get('counter') or 'not started'}\n\n{vote_note}",
        Episode,
    )
    ep.topic = f"Part {number}"
    ep.hashtags = list(dict.fromkeys(ep.hashtags + niche.hashtags))[:8]
    return ep, {"number": number}


def commit_episode(niche: Niche, ep: Episode) -> None:
    st = state.load(niche.slug)
    ser = st.setdefault("series", {"episode": 0, "story": [], "choice": None, "counter": ""})
    ser["episode"] += 1
    ser["story"].append(ep.summary)
    ser["choice"] = [ep.choice_a, ep.choice_b]
    ser["counter"] = ep.counter
    state.save(niche.slug, st)


def overlay_events(niche: Niche, ep: Episode, total: float) -> list[str]:
    """Counter pinned at the top all episode, plus the A/B choice card over the last seconds."""
    from .assemble import _ass_color, _esc, _ts
    accent = _ass_color(niche.accent_color)
    hi = _ass_color(niche.caption_color)
    label = niche.series.get("counter_label", "")
    counter = _esc(f"{label} {ep.counter}".strip().upper())
    start_choice = max(0.0, total - 5.0)
    return [
        f"Dialogue: 2,{_ts(0)},{_ts(total)},Head,,0,0,0,,{{\\an8\\pos(540,120)\\3c{accent}}}{counter}",
        f"Dialogue: 3,{_ts(start_choice)},{_ts(total)},Choice,,0,0,0,,{{\\an5\\pos(540,800)\\fad(200,0)\\c{hi}}}A{{\\c&H00FFFFFF&}}  {_esc(ep.choice_a.upper())}",
        f"Dialogue: 3,{_ts(start_choice + 0.4)},{_ts(total)},Choice,,0,0,0,,{{\\an5\\pos(540,1000)\\fad(200,0)\\c{hi}}}B{{\\c&H00FFFFFF&}}  {_esc(ep.choice_b.upper())}",
    ]
