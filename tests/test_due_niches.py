import sys
import unittest
from unittest import mock
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
import due_niches  # noqa: E402
from autopilot import publish  # noqa: E402

at = lambda day, h, m=0: datetime(2026, 12, day, h, m, tzinfo=timezone.utc)
videos = lambda *times: {"videos": [{"created": t.isoformat()} for t in times]}


class Slots(unittest.TestCase):
    def test_late_backup_start_finds_the_episode_made(self):
        self.assertTrue(due_niches.made(videos(at(23, 15)), at(23, 18, 30)))   # morning slot, 4 hours late
        self.assertTrue(due_niches.made(videos(at(23, 20)), at(24, 1, 30)))    # evening slot, after midnight

    def test_the_next_slot_is_not_blocked_by_the_last_episode(self):
        self.assertFalse(due_niches.made(videos(at(23, 15, 30)), at(23, 19, 20)))
        self.assertFalse(due_niches.made(videos(at(23, 15, 30)), at(23, 19, 15)))  # a few minutes early
        self.assertFalse(due_niches.made(videos(at(23, 20, 50)), at(24, 14, 20)))

    def test_a_failed_first_start_leaves_the_slot_open(self):
        self.assertFalse(due_niches.made({}, at(23, 20)))

    def test_an_episode_that_just_missed_its_slot_goes_out_soon(self):
        niche = mock.Mock(timezone="America/Denver", posting_times=["10:00", "15:00"])  # 17:00 and 22:00 UTC

        def when(now, **kw):
            with mock.patch.object(publish, "datetime", mock.Mock(now=lambda tz: now.astimezone(tz))):
                return publish.next_slot(niche, **kw).astimezone(timezone.utc)

        self.assertEqual(when(at(27, 16, 10), late=True), at(27, 17))
        self.assertEqual(when(at(27, 16, 50), late=True), at(27, 17, 10))
        self.assertEqual(when(at(27, 17, 30), late=True), at(27, 17, 50))
        self.assertEqual(when(at(27, 19, 40), late=True), at(27, 22))  # the 5 PM episode, made early
        self.assertEqual(when(at(27, 17, 30)), at(27, 22))

    def test_slots_match_the_workflow(self):
        island = next(p for p in (ROOT / "niches").rglob("facebook-island.yaml")).read_text()
        flow = yaml.safe_load((ROOT / ".github/workflows/produce.yml").read_text())
        crons = {c["cron"] for c in flow[True]["schedule"]}
        self.assertEqual(crons, {f"{t.minute} {t.hour} * * *" for t in (*due_niches.SLOTS, *due_niches.slots(island))})


if __name__ == "__main__":
    unittest.main()
