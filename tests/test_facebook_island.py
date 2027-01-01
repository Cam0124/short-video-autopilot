import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import due_niches  # noqa: E402
from autopilot import brief, config, direct, height, island, plot, stats  # noqa: E402

FILE = next((ROOT / "niches").rglob("facebook-island.yaml"))
DATA = yaml.safe_load(FILE.read_text())
NICHE = config.Niche(slug="facebook-island", **DATA)
NOW = datetime(2027, 1, 10, tzinfo=timezone.utc)


class FacebookIsland(unittest.TestCase):
    def setUp(self):
        self.was, self.dir = os.getcwd(), tempfile.mkdtemp()
        os.chdir(self.dir)
        self.addCleanup(os.chdir, self.was)

    def counts(self, slug, *subs):  # one count a day, the last one today
        p = Path("state/stats") / f"{slug}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"channel": [{"at": (NOW - timedelta(days=len(subs) - 1 - i)).isoformat(), "subscribers": n} for i, n in enumerate(subs)]}))

    def test_the_week_goes_to_whoever_climbed_most(self):
        self.assertEqual(height.race(NICHE), "")  # nothing to compare yet
        self.counts("facebook-island", 0, 5, 30)
        self.counts("tiny-island", 100, 500, 501, 502, 503, 504, 505, 506, 520)
        line = height.race(NICHE)
        self.assertIn("300 metres and climbed 300", line)
        self.assertIn("5,200 and climbed 200: we are climbing faster", line)
        self.assertIn("30 followers", height.brief(NICHE, 30, 0))

    def test_people_are_asked_to_comment_not_to_subscribe(self):
        ep = island.DesignedEpisode(scenes=[island.Beat(narration="one two", shot="pan", event="cheer")] * 9, title="t", description="d", hashtags=[],
                                    question="What now?", summary="s")
        for day in range(3):
            got = ep.model_copy(deep=True)
            island._add_rules(got, day, ask=True)
            text = " ".join([got.description, got.pinned_comment, *(b.narration + b.pop for b in got.scenes)]).lower()
            self.assertNotIn("subscri", text)
            self.assertIn("add me", text)

    def test_the_youtube_login_is_never_used_for_it(self):
        with mock.patch.object(direct, "_yt_token", side_effect=AssertionError), mock.patch.object(direct.zernio, "enabled", return_value=True), \
             mock.patch.object(direct.zernio, "followers", return_value=12), mock.patch.object(brief.state, "load", return_value={"videos": []}), \
             mock.patch.object(stats, "STATE_DIR", Path(self.dir) / "state"):
            self.assertIsNone(brief.collect(NICHE)["subscribers"])
            self.assertEqual(stats.collect(NICHE)["channel"][-1]["subscribers"], 12)

    def test_its_first_plot_is_not_the_other_islands(self):
        with mock.patch.object(plot.llm, "structured", side_effect=RuntimeError) as asked, self.assertRaises(RuntimeError):
            plot.current({}, "x", "", "", "", first=NICHE.series["first_threat"])
        self.assertNotIn(plot.FIRST_THREAT, asked.call_args.args[1])
        self.assertIn(NICHE.series["first_threat"], asked.call_args.args[1])

    def test_each_island_has_its_own_making_times(self):
        both = {"facebook-island": due_niches.slots(FILE.read_text()), "tiny-island": due_niches.SLOTS}
        folder = Path(self.dir)
        made = lambda slug, h, m: (folder / f"{slug}.json").write_text(json.dumps({"videos": [{"created": NOW.replace(hour=h, minute=m).isoformat()}]}))
        made("tiny-island", 14, 40), made("facebook-island", 2, 0)
        self.assertEqual(due_niches.due(both, folder, NOW.replace(hour=16, minute=45)), ["facebook-island"])
        made("facebook-island", 17, 5)
        self.assertEqual(due_niches.due(both, folder, NOW.replace(hour=19, minute=20)), ["tiny-island"])

    def test_the_post_text_is_short_and_has_five_hashtags(self):
        from autopilot import direct, island
        niche = SimpleNamespace(series={"villagers_from": ["facebook"]})
        got = direct._for_meta(niche, "facebook", f"A story.\n\n{island.ASK_RULES_TEXT}\n\n#shorts #story #a #b #story #c #d")
        self.assertEqual(got, "A story.\n\nComment 'add me' to join the village with your first name overhead.\n\n#reels #story #a #b #c")


if __name__ == "__main__":
    unittest.main()
