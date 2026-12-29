"""Shares an episode's frames out over GitHub's machines: python why/split.py <episode>.json prints parts=[0, 1, ...] and machines=N

GitHub runs 20 jobs at once for all our shows together. Short jobs free a machine every minute or two, so an island episode that
starts during a render gets its machines soon. Outside the island's hours the render may take nearly all of them."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

PARTS = 96   # about 14 frames each for a 45 second video, 15 to 30 minutes
DAY, NIGHT = 12, 18
NIGHT_FROM, NIGHT_TO = 22.5, 10.5   # start times, UTC: island episodes are made between about 14:00 and 22:15, and a render takes 2 to 3 hours


def parts(total: float, fps: int) -> list[int]:
    return list(range(min(PARTS, int(total * fps))))


def machines(now: datetime) -> int:
    hour = now.hour + now.minute / 60
    return NIGHT if hour >= NIGHT_FROM or hour < NIGHT_TO else DAY


if __name__ == "__main__":
    ep = json.loads(Path(sys.argv[1]).read_text())
    print(f"parts={parts(ep['total'], ep.get('fps', 24))}")
    print(f"machines={machines(datetime.now(timezone.utc))}")
