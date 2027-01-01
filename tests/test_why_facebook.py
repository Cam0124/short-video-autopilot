import importlib.util
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("why_facebook", Path(__file__).resolve().parent.parent / "why" / "facebook.py")
fb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fb)


def pages(*names):
    return mock.patch.object(fb.zernio, "_json", return_value={"pages": [{"id": f"id-{n}", "name": n} for n in names]})


class WhyFacebook(unittest.TestCase):
    def test_only_the_page_of_that_name(self):
        with mock.patch.object(fb.zernio, "account_id", return_value="fb"), mock.patch.object(fb.zernio, "_call"):
            with pages("Youbuildthisisland", "The Why Department"):
                self.assertEqual(fb.page_id(), "id-The Why Department")
            for found in (["Youbuildthisisland"], [], ["The Why Department", "The Why Department"]):
                with pages(*found), self.assertRaises(SystemExit) as stop:
                    fb.page_id()
                self.assertNotIn("island", str(stop.exception).lower())

    def test_counts_only_its_own_followers(self):
        found = [{"platform": "facebook", "displayName": "Youbuildthisisland", "followersCount": 900}, {"platform": "facebook", "displayName": "The Why Department", "followersCount": 4}]
        with mock.patch.object(fb.zernio, "accounts", return_value=found), mock.patch.object(fb, "the_page", return_value={"id": "1", "fan_count": 3}):
            self.assertEqual(fb.followers(), 4)
            del found[1]
            self.assertEqual(fb.followers(), 3)

    def test_leaves_the_ai_line_out(self):
        text = "Because.\n\nWho has the AI? Tell us.\n\nMade with AI and animated in 3D.\n\n#why #shorts"
        self.assertEqual(fb.facebook_text(text), "Because.\n\nWho has the AI? Tell us.\n\n#why #reels")

    def test_cleaning_changes_only_the_text(self):
        old = {"status": "scheduled", "scheduledFor": "t", "content": "A\n\nMade with AI.", "mediaItems": [{"url": "u"}], "platforms": [{"platformSpecificData": {"pageId": "1"}}]}
        with mock.patch.object(fb.zernio, "_call") as call, mock.patch.object(fb.zernio, "_json", side_effect=[old, {}, {**old, "content": "A"}]):
            self.assertIn("still scheduled", fb.clean("p"))
            self.assertEqual(call.call_args_list[1].kwargs["json"], {"content": "A"})
        with mock.patch.object(fb.zernio, "_call"), mock.patch.object(fb.zernio, "_json", side_effect=[old, {}, {**old, "content": "A", "mediaItems": []}]):
            self.assertRaises(SystemExit, fb.clean, "p")

    def test_posts_to_that_page_at_the_time(self):
        episode = {"title": "Why?", "description": "Because. #shorts", "total": 45}
        when = datetime.now(timezone.utc) + timedelta(hours=1)
        made = mock.Mock(status_code=201, ok=True, json=lambda: {"post": {"_id": "p1", "status": "scheduled"}})
        with mock.patch.object(fb.zernio, "account_id", return_value="fb"), mock.patch.object(fb.zernio, "_upload", return_value="u"), \
             mock.patch.object(fb.zernio, "_call", return_value=made) as call:
            self.assertEqual(fb.post("page1", Path("x.mp4"), episode, when.isoformat()), "p1")
            self.assertRaises(SystemExit, fb.post, "page1", Path("x.mp4"), episode, "2026-01-01T00:00:00Z")
        body = call.call_args.kwargs["json"]
        self.assertEqual(body["platforms"][0]["platformSpecificData"]["pageId"], "page1")
        self.assertEqual(body["scheduledFor"], when.isoformat(timespec="seconds"))
        self.assertIn("#reels", body["content"])


if __name__ == "__main__":
    unittest.main()
