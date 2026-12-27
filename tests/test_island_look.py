import math
import unittest
from pathlib import Path
from typing import get_args
from unittest import mock

from autopilot import designer, island, voice


class Materials(unittest.TestCase):
    PART = {"shape": "box", "color": "red", "x": 0, "y": 1, "z": 0, "w": 1, "h": 1, "d": 1}

    def test_old_designs_stay_plain(self):
        p = designer.Part(**self.PART)
        self.assertEqual((p.finish, p.pattern), ("matte", "none"))

    def test_materials_and_patterns_are_kept(self):
        p = designer.Part(**self.PART, finish="cloth", pattern="stripes", color2="gold").model_dump()
        self.assertEqual((p["finish"], p["pattern"], p["color2"]), ("cloth", "stripes", "#ffd700"))

    def test_every_material_is_drawn_and_explained(self):
        props = (Path(__file__).parent.parent / "render3d" / "props.js").read_text()
        for field in ("finish", "pattern"):
            for name in get_args(designer.Part.model_fields[field].annotation):
                if name == "none":
                    continue
                self.assertRegex(props, rf"(\b{name}: \(|'{name}'|FINISH\.{name} )")
                self.assertIn(name, designer.SYSTEM)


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


class Coins(unittest.TestCase):
    def kinds(self, **beat):
        b = {"narration": "x", "shot": "crowd"} | beat
        ep = island.DesignedEpisode(scenes=[b], title="t", description="d", hashtags=[], summary="s")
        world = {"size": 1, "villagers": 0, "buildings": [{"id": "b1", "type": "well", "x": 3, "z": 0}]}
        return [(e["type"], e.get("lost", False)) for e in island.build_spec(mock.Mock(slug="x"), world, ep, [(0, 2)], 0)["events"]]

    def test_lost_coins_drift_away_but_spent_ones_do_not(self):
        self.assertEqual(self.kinds(coins_change=5), [("coins", False)])
        self.assertEqual(self.kinds(coins_change=-5), [("coins", True)])
        self.assertEqual(self.kinds(coins_change=-5, event="coins"), [("coins", True)])
        self.assertEqual(self.kinds(coins_change=-5, event="remove", remove_id="b1"), [("remove", False)])


class Moods(unittest.TestCase):
    def spec(self, *beats, length=4):
        ep = island.DesignedEpisode(scenes=[{"narration": "x", "shot": "crowd"} | b for b in beats], title="t", description="d", hashtags=[], summary="s")
        world = {"size": 1, "villagers": 0, "buildings": [{"id": "b1", "type": "well", "x": 3, "z": 0}]}
        return island.build_spec(mock.Mock(slug="x"), world, ep, [(i * length, (i + 1) * length) for i in range(len(beats))], 0)["shots"]

    def test_the_writer_decides_and_words_are_the_backup(self):
        self.assertEqual({s["mood"] for s in self.spec({"mood": "angry", "narration": "They won!"})}, {"angry"})
        self.assertEqual({s["mood"] for s in self.spec({"narration": "The crows stole it."})}, {"angry"})
        self.assertEqual({s["mood"] for s in self.spec({"narration": "A farm."})}, {""})

    def test_big_moments_cut_to_pips_face(self):
        shots = self.spec({"event": "remove", "remove_id": "b1", "shot": "closeup"}, {"shot": "establish"})
        self.assertEqual([(s["camera"], s.get("react", False)) for s in shots[:2]], [("closeup", False), ("pip", True)])
        self.assertGreaterEqual(shots[0]["end"], 1.7)
        self.assertFalse(any(s.get("react") for s in self.spec({"event": "crumble"}, {"shot": "pip"})))


class Acts(unittest.TestCase):
    def first(self, **beat):
        s = Moods.spec(self, {"shot": "crowd"}, beat, length=2)[1]
        return s["camera"], s["act"]

    def test_the_writer_decides(self):
        self.assertEqual(self.first(shot="closeup", target="b1", act="float"), ("closeup", "float"))
        self.assertEqual(self.first(shot="crowd", act="sleep"), ("crowd", "sleep"))
        self.assertEqual(self.first(shot="crowd", act="run"), ("chase", "run"))
        self.assertEqual(self.first(shot="crowd", act="spin"), ("crowd", ""))  # there is no building to spin

    def test_the_words_are_the_backup(self):
        self.assertEqual(self.first(shot="closeup", target="b1", narration="The well shakes."), ("closeup", "shake"))
        self.assertEqual(self.first(shot="closeup", target="b1", narration="A coin floats out of the well."), ("closeup", ""))
        self.assertEqual(self.first(shot="closeup", target="b1", narration="The well never shakes."), ("closeup", ""))
        self.assertEqual(self.first(shot="crowd", narration="Everyone fell asleep."), ("crowd", "sleep"))

    def test_pip_joins_the_building_the_words_are_about(self):
        self.assertEqual(self.first(shot="closeup", target="b1", narration="Pip sniffs the well."), ("meet", ""))
        self.assertEqual(self.first(shot="meet"), ("pip", ""))  # nothing to meet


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
