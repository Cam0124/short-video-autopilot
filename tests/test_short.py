import unittest

from autopilot import island


class ShortBuilds(unittest.TestCase):
    def test_every_swap_finds_its_line(self):
        system = island._short_system(island.SYSTEM.format(channel="x", bible="y", next_ids="b1"))
        self.assertIn("about 40 seconds", system)
        self.assertNotIn("150 to 170", system)

    def test_short_flag_survives_the_packed_script(self):
        base = {k: "" for k, f in island.WorldEpisode.model_fields.items() if f.is_required()}
        ep = island.DesignedEpisode(**{**base, "scenes": [], "hashtags": [], "sources": [], "featured_comment": -1, "time_of_day": "day"}, short=True)
        self.assertTrue(island.DesignedEpisode.model_validate(ep.model_dump()).short)


if __name__ == "__main__":
    unittest.main()
