"""How high the island floats. Every subscriber lifts it 10 metres, and each height goal has something new up there (Cameron, Dec 28).
The count is the channel's subscriber total, so people who keep their subscriptions private still lift the island."""
from __future__ import annotations

import json
from pathlib import Path

METRES = 10  # per subscriber


def goals(niche) -> list[dict]:
    return sorted(niche.series.get("heights") or [], key=lambda g: g["subs"])


def latest_subs(slug: str) -> int | None:
    """The newest subscriber total from the daily stats (state/stats), or None if there is none yet."""
    try:
        chan = json.loads((Path("state") / "stats" / f"{slug}.json").read_text()).get("channel") or []
        return int(chan[-1]["subscribers"]) if chan else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def metres(subs: int) -> int:
    return subs * METRES


def reached(niche, subs: int) -> list[dict]:
    return [g for g in goals(niche) if g["subs"] <= subs]


def next_goal(niche, subs: int) -> dict | None:
    return next((g for g in goals(niche) if g["subs"] > subs), None)


def fresh(niche, subs: int, seen: int) -> dict | None:
    """The highest goal reached since the last episode that showed one."""
    new = [g for g in reached(niche, subs) if g["subs"] > seen]
    return new[-1] if new else None


def progress(niche, subs: int) -> tuple[str, float] | None:
    """The HUD bar: how far from the last goal to the next one."""
    nxt = next_goal(niche, subs)
    if not nxt:
        return None
    low = max([0] + [g["subs"] for g in reached(niche, subs)])
    return f"{metres(nxt['subs']):,} m: {nxt['name']}", 100 * (subs - low) / max(1, nxt["subs"] - low)


def brief(niche, subs: int, seen: int) -> str:
    nxt, new = next_goal(niche, subs), fresh(niche, subs, seen)
    lines = [f"HEIGHT: every subscriber lifts the island {METRES} metres and joins the village. The island is at {metres(subs):,} metres ({subs} subscribers)."]
    if nxt:
        lines.append(f"Next height goal: {metres(nxt['subs']):,} metres, the {nxt['name']}: {nxt['what']}.")
    if new:
        lines.append(f"JUST REACHED: {metres(new['subs']):,} metres, the {new['name']}: {new['what']}. This is today's big moment: the island rises "
                     "into it and the episode shows what is up here in 2 to 4 beats (custom builds are fine), alongside the rest.")
    lines.append("You may give the height and the next goal in one beat of at most 12 words (\"We're at 390 metres. At 500 we break through "
                 "the clouds.\"), but don't explain how subscribing works: that is added for you.")
    return "\n".join(lines)
