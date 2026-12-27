import json
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from autopilot import __main__ as cli
from autopilot import brief, engage, island, llm, writer
from autopilot.config import load_niche

NOW = datetime.now(timezone.utc).isoformat()
COMMENTS = [{"platform": "youtube", "post_id": "p", "id": "c1", "user": "SkyBiscuit", "user_id": "u1", "own": False, "text": "build a moat of jelly", "likes": 9},
            {"platform": "youtube", "post_id": "p", "id": "c2", "user": "Me", "user_id": "u0", "own": True, "text": "pinned", "likes": 0}]


def fake_answers(prompt: str) -> dict:
    """What a Claude session would write for each kind of prompt."""
    if "You screen viewer names" in prompt:
        return {"safe_names": list(range(9)), "comments": [{"index": 0, "safe": True, "idea": True}]}
    if "You plan the running plot" in prompt:
        return {"title": "Crow invasion", "threat": "t", "signs": ["s"] * 6, "weakness": "w", "stakes": "s", "reward": "r"}
    if "3D toy designer" in prompt:
        part = {"shape": "box", "color": "#ff0000", "x": 0, "y": 1, "z": 0, "w": 1, "h": 1, "d": 1}
        return {"designs": [{"name": "jelly moat", "size": "large", "parts": [part] * 12}]}
    if "comment section" in prompt:
        return {"replies": {"0": "Jelly it is!"}}
    beats = [{"narration": "The crows are coming for us right now", "shot": "pip"} for _ in range(20)]
    beats[2] |= {"event": "build", "build": "custom", "custom_name": "jelly moat", "custom_look": "a red ring", "from_comment": 0}
    return {"scenes": beats, "title": "T", "description": "D", "hashtags": [], "summary": "S", "question": "How do we stop the crows?"}


class Writer(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "brief").mkdir()
        self.state = {"videos": [{"id": "v1", "status": "posted", "title": "Day 1", "post_ids": {"youtube": "p"}}]}
        for p in (mock.patch.object(brief, "STATE_DIR", self.tmp), mock.patch.object(writer, "OUT_DIR", self.tmp),
                  mock.patch("autopilot.state.load", side_effect=lambda s: json.loads(json.dumps(self.state))),
                  mock.patch.object(engage, "comments"), mock.patch("autopilot.direct.subscribers")):
            p.start()
            self.addCleanup(p.stop)

    def write(self, made=NOW):
        brief.path("tiny-island").write_text(json.dumps({"made": made, "comments": {"v1": COMMENTS}, "subscribers": []}))
        desk = self.tmp / "writer" / "tiny-island"
        for _ in range(12):
            code = writer.run("tiny-island")
            if code != 3:
                return code, desk
            for ask in desk.glob("*.ask.md"):
                answer = desk / ask.name.replace(".ask.md", ".answer.json")
                if not answer.exists():
                    answer.write_text(json.dumps(fake_answers(ask.read_text())))
        self.fail("never finished")

    def test_answers_become_a_script_the_run_accepts(self):
        code, desk = self.write()
        self.assertEqual(code, 0)
        self.assertIsNone(llm.ANSWER)
        script = writer.unpack((desk / "script.b64").read_text())
        self.assertEqual(script["_replies"], {"c1": "Jelly it is!"})  # never the channel's own comment
        self.assertEqual(script["used_comments"], ["c1"])
        self.assertEqual(self.produce(desk / "script.json").topic, "Day 1")

    def test_old_comments_are_refused(self):
        self.assertEqual(self.write("2026-01-01T00:00:00+00:00")[0], 2)

    def test_a_script_for_another_day_or_a_broken_one_is_rewritten(self):
        _, desk = self.write()
        script = json.loads((desk / "script.json").read_text())
        for bad in (json.dumps({**script, "topic": "Day 9"}), "{}", "not json"):
            (desk / "bad.json").write_text(bad)
            self.assertEqual(self.produce(desk / "bad.json"), "written again")

    def produce(self, script: Path):
        """The episode that a run given this script would render."""
        used = []
        args = types.SimpleNamespace(prepare=None, finish=None, script_file=str(script), backup=True, no_publish=True)
        again = mock.Mock(title="again")
        stop = lambda ep: used.append("written again" if ep is again else ep) or (_ for _ in ()).throw(InterruptedError)
        with mock.patch.object(island, "write_episode", return_value=(again, [])), mock.patch.object(cli.scriptmod, "full_narration", side_effect=stop), \
                self.assertRaises(InterruptedError):
            cli.produce_world(args, load_niche("tiny-island"), "id", self.tmp)
        return used[0]

    def test_ready_replies_are_sent_without_asking_a_model(self):
        engage.comments.side_effect = lambda n, v, limit=50: COMMENTS
        with mock.patch.object(engage, "reply", return_value=True) as sent, mock.patch.object(engage, "draft_replies") as asked, \
                mock.patch("autopilot.state.save") as saved:
            self.assertEqual(engage.reply_round(load_niche("tiny-island"), drafts={"c1": "Hi!", "c2": "no"}), 1)
        asked.assert_not_called()
        self.assertEqual(sent.call_args.args[1]["id"], "c1")
        self.assertEqual(saved.call_args.args[1]["videos"][0]["replied"], ["c1"])


if __name__ == "__main__":
    unittest.main()
