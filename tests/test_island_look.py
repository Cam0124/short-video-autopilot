import math
import unittest
from unittest import mock

from autopilot import island, voice


class Water(unittest.TestCase):
    def test_waterfall_avoids_buildings_already_on_the_island(self):
        old = [{"type": "castle", "x": 6 * math.cos(a), "z": 6 * math.sin(a)} for a in (0, 1.5, 3, 4)]
        angle = island._water_angle(old)
        self.assertFalse(any(island._in_water(angle, b["x"], b["z"], 1.7) for b in old))

    def test_no_waterfall_on_a_full_island(self):
        ring = [{"type": "castle", "x": 5 * math.cos(k / 2), "z": 5 * math.sin(k / 2)} for k in range(13)]
        self.assertIsNone(island._water_angle(ring))

    def test_new_buildings_stay_out_of_the_water(self):
        w = {"size": 0.5, "buildings": [], "water": 3.1}
        for i in range(12):
            x, z = island._spot(w, 1.0, f"b{i}")
            self.assertFalse(island._in_water(3.1, x, z, 1.0))
            w["buildings"].append({"type": "house", "x": x, "z": z})


class Align(unittest.TestCase):
    def times(self, heard, text, total=4.0):
        with mock.patch.object(voice, "_heard", return_value=heard), mock.patch.object(voice, "duration", return_value=total):
            return [round(w.start, 2) for w in voice.align("x", text)]

    def test_misheard_words_are_spread_between_neighbours(self):
        got = self.times([("the", 0.5), ("crows", 0.8), ("stole", 1.2), ("pips", 1.6), ("hat", 2.4)], "The crows stole Pip's hat!")
        self.assertEqual((got[:3], got[4]), ([0.5, 0.8, 1.2], 2.4))
        self.assertTrue(1.2 < got[3] < 2.4)

    def test_wrong_audio_is_rejected(self):
        self.assertRaises(RuntimeError, self.times, [("something", 0.1), ("else", 0.5)], "The crows stole the hat")


class Fire(unittest.TestCase):
    def test_a_build_shoots_in_its_own_way(self):
        laser = {"type": "custom", "name": "anti crow laser", "blueprint": {"parts": [{"finish": "glow", "color": "#ff5fd2"}]}}
        self.assertEqual(island._blast(laser, "It zaps the lead crow."), {"style": "beam", "color": "#ff5fd2", "hit": "crow"})
        self.assertEqual(island._blast({"type": "custom", "name": "pizza cannon"}, "It fires!")["style"], "shot")
        self.assertEqual(island._blast({"type": "well"}, "It erupts."), {"style": "burst", "color": "#ffb02e"})

    def test_words_that_mean_shooting(self):
        self.assertTrue(island.FIRES.search("The laser fires twice"))
        self.assertFalse(island.FIRES.search("The campfires glow and the fire is warm"))


if __name__ == "__main__":
    unittest.main()
