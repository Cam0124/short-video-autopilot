"""Prints the niches still missing an episode for the current making slot, as a JSON list.

usage: due_niches.py <folder with the latest state files>. Two things start each slot's run (see produce.yml), so the
second one must find nothing left to do. Keep SLOTS equal to the cron lines there."""
import json
import sys
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

SLOTS = (time(14, 20), time(19, 20))  # UTC
EARLY = timedelta(minutes=10)         # a start this much before the slot still belongs to it


def slot_start(now: datetime) -> datetime:
    starts = [datetime.combine(now.date() - timedelta(days=d), t, timezone.utc) for d in (0, 1) for t in SLOTS]
    return max(s for s in starts if s - EARLY <= now) - EARLY


def made(state: dict, now: datetime) -> bool:
    return any(datetime.fromisoformat(v["created"]) >= slot_start(now) for v in state.get("videos", []) if v.get("created"))


def due(niches: list[str], folder: Path, now: datetime) -> list[str]:
    load = lambda n: json.loads(p.read_text()) if (p := folder / f"{n}.json").exists() else {}
    return [n for n in niches if not made(load(n), now)]


if __name__ == "__main__":
    print(json.dumps(due(sorted(p.stem for p in Path("niches").glob("*.yaml")), Path(sys.argv[1]), datetime.now(timezone.utc))))
