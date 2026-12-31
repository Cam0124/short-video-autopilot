"""How high the island floats. Every subscriber lifts it 10 metres, and each height goal has something new up there (Cameron, Dec 28).
The count is the channel's subscriber total, so people who keep their subscriptions private still lift the island."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from .config import villagers_from

METRES = 10  # per subscriber
RACE_DAYS = 7


def fans(niche, n: int = 2) -> str:
    """What this island's own platform calls the people who lift it."""
    return ("subscriber" if "youtube" in villagers_from(niche) else "follower") + "s" * (n != 1)


def goals(niche) -> list[dict]:
    return sorted(niche.series.get("heights") or [], key=lambda g: g["subs"])


def latest_subs(slug: str) -> int | None:
    """The newest subscriber total from the daily stats (state/stats), or None if there is none yet."""
    try:
        chan = json.loads((Path("state") / "stats" / f"{slug}.json").read_text()).get("channel") or []
        return int(chan[-1]["subscribers"]) if chan else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def climb(slug: str, days: int = RACE_DAYS) -> tuple[int, int] | None:
    """(height now, metres climbed in the last days). An island younger than that counts from its first number."""
    try:
        chan = json.loads((Path("state") / "stats" / f"{slug}.json").read_text())["channel"]
        at = lambda c: datetime.fromisoformat(c["at"])
        start = at(chan[-1]) - timedelta(days=days)
        before = next((c for c in reversed(chan) if at(c) <= start), chan[0])
        return metres(int(chan[-1]["subscribers"])), metres(int(chan[-1]["subscribers"]) - int(before["subscribers"]))
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def race(niche) -> str:
    """The race against the island of another platform (series.rival: {slug, name}), won by climbing the most in a week."""
    rival = niche.series.get("rival")
    ours, theirs = (climb(niche.slug), climb(rival["slug"])) if rival else (None, None)
    if not ours or not theirs:
        return ""
    lead = "we are climbing faster" if ours[1] > theirs[1] else f"{rival['name']} is climbing faster" if theirs[1] > ours[1] else "it is a tie"
    return (f"THE RACE: our island races {rival['name']}, another real island of this show. Whoever climbs most in {RACE_DAYS} days wins the week. "
            f"We are at {ours[0]:,} metres and climbed {ours[1]:,} in the last week. They are at {theirs[0]:,} and climbed {theirs[1]:,}: {lead}. "
            "A line with both heights is added for you; you may tease the other island once more as friendly rivalry. Never make up what the other island did.")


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
    lines = [f"HEIGHT: every {fans(niche, 1)} lifts the island {METRES} metres{' and joins the village' if fans(niche) == 'subscribers' else ''}. "
             f"The island is at {metres(subs):,} metres ({subs} {fans(niche, subs)})."]
    if nxt:
        lines.append(f"Next height goal: {metres(nxt['subs']):,} metres, the {nxt['name']}: {nxt['what']}.")
    if new:
        lines.append(f"JUST REACHED: {metres(new['subs']):,} metres, the {new['name']}: {new['what']}. This is today's big moment: the island rises "
                     "into it and the episode shows what is up here in 2 to 4 beats (custom builds are fine), alongside the rest.")
    lines.append("Say the next goal in one beat of at most 12 words, and let it matter to the story (\"At 500 metres we break through "
                 f"the clouds.\"). Don't explain how {'subscribing' if fans(niche) == 'subscribers' else 'following'} works or give our height and the race: a line with those is added for you.")
    if line := race(niche):
        lines.append(line)
    return "\n".join(lines)
