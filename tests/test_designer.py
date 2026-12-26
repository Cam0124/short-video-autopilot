import unittest
from unittest import mock

from autopilot import designer, island


def part(**kw):
    return {"shape": "box", "color": "#ff0000", "x": 0, "y": 1, "z": 0, "w": 1, "h": 2, "d": 1, **kw}


def blueprint(name="x", parts=8, size="large"):
    return designer.Blueprint(name=name, size=size, parts=[part()] * parts)


class Designer(unittest.TestCase):
    def test_sloppy_values_are_fixed(self):
        p = designer.Part(**part(color="red", w=-3, h=0, y=900))
        self.assertEqual((p.color, p.w, p.h, p.y), ("#ff0000", 3, 0.03, 12))
        self.assertEqual([designer.Part(**part(color=c)).color for c in ("#fc0", "LightGrey", "rgb(1, 2, 3)", "shiny stuff")], ["#ffcc00", "#d3d3d3", "#010203", "#cccccc"])

    def test_retries_when_designs_are_missing_or_thin(self):
        answers = [designer.Blueprints(designs=[blueprint(parts=2)]), designer.Blueprints(designs=[blueprint("other")])]
        with mock.patch.object(designer.llm, "structured", side_effect=answers):
            self.assertEqual(designer.design([("toilet house", "big")])[0].name, "toilet house")
        with mock.patch.object(designer.llm, "structured", return_value=designer.Blueprints(designs=[])):
            self.assertRaises(RuntimeError, designer.design, [("toilet house", "big")])

    def test_gemini_must_fill_every_field(self):
        beat = designer.llm._inline_refs(island.WorldEpisode.model_json_schema())["properties"]["scenes"]["items"]
        self.assertEqual(set(beat["required"]), set(beat["properties"]))

    def test_custom_builds_are_saved_in_the_world(self):
        beats = [{"narration": "a", "shot": "push", "event": "build", "build": "well"},
                 {"narration": "b", "shot": "push", "event": "build", "build": "custom", "custom_name": "toilet house"}]
        ep = island.DesignedEpisode(scenes=beats, title="t", description="d", hashtags=[], question="What next?",
                                    summary="s", designs=[blueprint("toilet house")])
        world, _ = island._apply({"size": 0.4, "coins": 100, "day": 1, "villagers": 6, "buildings": [], "next_id": 1}, ep)
        well, toilet = world["buildings"]
        self.assertNotIn("blueprint", well)
        self.assertEqual((toilet["name"], len(toilet["blueprint"]["parts"])), ("toilet house", 8))
        self.assertGreater(((well["x"] - toilet["x"]) ** 2 + (well["z"] - toilet["z"]) ** 2) ** 0.5, 0.7 + 1.9)


if __name__ == "__main__":
    unittest.main()
