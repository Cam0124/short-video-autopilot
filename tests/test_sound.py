import tempfile
import unittest
from pathlib import Path
from typing import get_args

import numpy as np
import soundfile

from autopilot import island, sound


class Bed(unittest.TestCase):
    def bed(self, events, music=False):
        spec = {"duration": 8.0, "world": {}, "shots": [{"start": 0}], "events": events}
        with tempfile.TemporaryDirectory() as d:
            return soundfile.read(sound.bed(spec, 9, Path(d) / "bed.wav", music))[0]

    def test_every_event_is_heard_when_it_happens(self):
        for kind in set(get_args(island.Event)) - {"none"}:
            got = np.abs(self.bed([{"t": 3.0, "type": kind}]))
            self.assertEqual(got[:int(2.9 * sound.SR)].max(), 0, kind)
            self.assertGreater(got[int(3 * sound.SR):].max(), 0.05, kind)

    def test_a_full_bed_does_not_clip_even_when_events_start_early_or_late(self):
        got = self.bed([{"t": t, "type": k} for t, k in ((-0.8, "build"), (2, "attack"), (2, "coins"), (7.9, "fireworks"))], music=True)
        self.assertEqual(len(got), 8 * sound.SR + 1)
        self.assertLess(np.abs(got).max(), 0.95)
