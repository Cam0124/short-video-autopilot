import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path

spec = importlib.util.spec_from_file_location("why_split", Path(__file__).resolve().parent.parent / "why" / "split.py")
split = importlib.util.module_from_spec(spec)
spec.loader.exec_module(split)


class WhySplit(unittest.TestCase):
    def test_every_frame_is_drawn_once(self):
        for total, fps in ((45.35, 30), (31.66, 24), (2.0, 24)):
            frames, parts = int(total * fps), split.parts(total, fps)
            drawn = [f for p in parts for f in range(p, frames, len(parts))]
            self.assertEqual(sorted(drawn), list(range(frames)))
            self.assertTrue(all(p < frames for p in parts))

    def test_leaves_machines_for_the_island(self):
        at = lambda h, m=0: split.machines(datetime(2026, 12, 29, h, m, tzinfo=timezone.utc))
        self.assertEqual({at(11), at(14, 20), at(16, 45), at(19, 20), at(21, 45)}, {split.DAY})
        self.assertEqual({at(22, 45), at(1), at(6)}, {split.NIGHT})


if __name__ == "__main__":
    unittest.main()
