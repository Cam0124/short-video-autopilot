"""Prints the niches still missing an episode for the current making slot, as a JSON list.

usage: due_niches.py <folder with the latest state files> [one niche]. Two things start each slot's run (see produce.yml), so the
second one must find nothing left to do. Keep SLOTS equal to the cron lines there."""
import json
import re
import sys
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

SLOTS = (time(14, 20), time(19, 20))  # UTC; a niche file can have its own, as making_times: ["21:45"]
EARLY = timedelta(minutes=10)         # a start this much before the slot still belongs to it


def slots(yaml_text: str) -> tuple:
    line = re.search(r"^making_times:(.*)$", yaml_text, re.M)  # no yaml module where this runs
    return tuple(time(int(h), int(m)) for h, m in re.findall(r"(\d+):(\d+)", line[1])) if line else SLOTS


def slot_start(now: datetime, times=SLOTS) -> datetime:
    starts = [datetime.combine(now.date() - timedelta(days=d), t, timezone.utc) for d in (0, 1) for t in times]
    return max(s for s in starts if s - EARLY <= now) - EARLY


def made(state: dict, now: datetime, times=SLOTS) -> bool:
    return any(datetime.fromisoformat(v["created"]) >= slot_start(now, times) for v in state.get("videos", []) if v.get("created"))


def due(niches: dict[str, tuple], folder: Path, now: datetime) -> list[str]:
    load = lambda n: json.loads(p.read_text()) if (p := folder / f"{n}.json").exists() else {}
    return [n for n, times in sorted(niches.items()) if not made(load(n), now, times)]


if __name__ == "__main__":
    print(json.dumps(due({p.stem: slots(p.read_text()) for p in Path("niches").glob("*.yaml") if sys.argv[2:] in ([], [""], [p.stem])}, Path(sys.argv[1]), datetime.now(timezone.utc))))
