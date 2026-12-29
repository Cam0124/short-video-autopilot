import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("private_state", Path(__file__).parent.parent / "scripts" / "private_state.py")
ps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ps)


class PrivateState(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "niches").mkdir(), (self.root / "state").mkdir()
        (self.root / "niches" / "isle.yaml").touch()
        self.story = self.root / "state" / "isle.json"
        self.releases, self.blobs, self.clock = [], {}, 0
        for p in (mock.patch.object(ps, "ROOT", self.root), mock.patch.object(ps, "gh", self.gh), mock.patch("builtins.print")):
            p.start()
            self.addCleanup(p.stop)

    def gh(self, *a):
        path = next(x for x in a if "/" in x and not x.startswith("Accept") and not x.startswith("Content"))
        if "-X" not in a:
            return json.dumps(self.releases).encode() if "?per_page" in path else self.blobs[int(path.rsplit("/", 1)[1])]
        if a[1] == "DELETE":
            i = int(path.rsplit("/", 1)[1])
            self.releases[0]["assets"] = [x for x in self.releases[0]["assets"] if x["id"] != i]
            return b""
        if "?name=" in path:
            self.clock += 1
            self.blobs[self.clock] = Path(a[-1]).read_bytes()
            name = path.split("?name=")[1].split(".2")[0] + f".2{self.clock:05}.json"  # the real stamps have whole seconds
            self.releases[0]["assets"].append({"id": self.clock, "name": name, "state": "uploaded"})
            return b"{}"
        self.releases.append({"name": ps.NAME, "draft": True, "assets": [], "upload_url": "https://up/assets{?name}"})
        return json.dumps(self.releases[-1]).encode()

    def test_newest_copy_wins_and_old_ones_are_dropped(self):
        for n in range(ps.KEEP + 3):
            self.story.write_text(json.dumps({"n": n}))
            ps.push()
        ps.push()  # nothing changed, nothing saved
        self.assertEqual(self.clock, ps.KEEP + 3)
        self.assertEqual(len(self.releases[0]["assets"]), ps.KEEP)
        self.story.unlink()
        self.releases[0]["assets"].append({"id": 999, "name": "story.isle.299999.json", "state": "starter"})  # a broken upload
        ps.pull()
        self.assertEqual(json.loads(self.story.read_text()), {"n": ps.KEEP + 2})

    def test_never_goes_on_without_the_story(self):
        with self.assertRaises(SystemExit):
            ps.pull()
        self.story.write_text("{}")
        ps.pull()  # before the first save, the copy in git counts
        self.releases.append({"name": ps.NAME, "draft": True, "assets": []})
        with self.assertRaises(SystemExit):
            ps.pull()

    def test_only_an_island_marked_as_new_starts_without_a_story(self):
        self.story.write_text('{"n": 1}')
        ps.push()
        new = self.root / "niches" / "new.yaml"
        new.write_text("name: x\n")
        with self.assertRaises(SystemExit):
            ps.pull()
        new.write_text("name: x\nstart_fresh: true\n")
        ps.pull()
        self.assertEqual(json.loads((self.root / "state" / "new.json").read_text()), {"videos": []})
        self.assertEqual(json.loads(self.story.read_text()), {"n": 1})

    def test_a_published_release_is_refused(self):
        self.releases.append({"name": ps.NAME, "draft": False, "assets": []})
        with self.assertRaises(SystemExit):
            ps.push()


if __name__ == "__main__":
    unittest.main()
