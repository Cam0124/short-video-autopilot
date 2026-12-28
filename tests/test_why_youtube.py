import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("why_youtube", Path(__file__).resolve().parent.parent / "why" / "youtube.py")
yt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(yt)


def answer(body, ok=True, headers=None):
    return mock.Mock(ok=ok, json=lambda: body, headers=headers or {}, raise_for_status=lambda: None)


class WhyYouTube(unittest.TestCase):
    def test_never_uses_the_island_token(self):
        with mock.patch.dict(yt.os.environ, {"YT_CLIENT_ID": "a", "YT_CLIENT_SECRET": "b", "YT_REFRESH_TOKEN": "island"}, clear=True), \
             mock.patch.object(yt.requests, "post") as post:
            self.assertRaises(SystemExit, yt.headers)
            post.assert_not_called()

    def test_stops_on_another_channel(self):
        for items in ([{"snippet": {"title": "Another", "customUrl": "@you_build_this_island"}}],
                      [{"snippet": {"title": "The Why Department", "customUrl": "@you_build_this_island"}}], [{"snippet": {}}], []):
            with mock.patch.object(yt.requests, "get", return_value=answer({"items": items})):
                self.assertRaises(SystemExit, yt.own_channel, {})
        with mock.patch.object(yt.requests, "get", return_value=answer({"items": [{"snippet": {"title": "The Why Department"}}]})):
            self.assertTrue(yt.own_channel({}))

    def test_private_without_a_time_and_no_upload_for_a_past_time(self):
        with tempfile.NamedTemporaryFile(suffix=".mp4") as f, mock.patch.object(yt.requests, "post", return_value=answer({}, headers={"Location": "x"})) as post, \
             mock.patch.object(yt.requests, "put", return_value=answer({"id": "v"})):
            ep = {"title": "t", "description": "d"}
            yt.post({}, Path(f.name), ep)
            self.assertEqual(post.call_args.kwargs["json"]["status"]["privacyStatus"], "private")
            self.assertNotIn("publishAt", post.call_args.kwargs["json"]["status"])
            yt.post({}, Path(f.name), ep, "2999-01-01T17:00:00Z")
            self.assertEqual(post.call_args.kwargs["json"]["status"]["publishAt"], "2999-01-01T17:00:00Z")
            post.reset_mock()
            self.assertRaises(SystemExit, yt.post, {}, Path(f.name), ep, "2020-01-01T00:00:00Z")
            post.assert_not_called()

    def test_hold_clears_the_schedule_but_leaves_public_videos(self):
        planned, held = ({"items": [{"status": {"privacyStatus": "private", **x}}]} for x in ({"publishAt": "2999-01-01T17:00:00Z"}, {}))
        with mock.patch.object(yt.requests, "get", side_effect=[answer(planned), answer(held)]), mock.patch.object(yt.requests, "put", return_value=answer({})) as put:
            yt.hold({}, "v")
            self.assertNotIn("publishAt", put.call_args.kwargs["json"]["status"])
        with mock.patch.object(yt.requests, "get", return_value=answer({"items": [{"status": {"privacyStatus": "public"}}]})), mock.patch.object(yt.requests, "put") as put:
            self.assertRaises(SystemExit, yt.hold, {}, "v")
            put.assert_not_called()


if __name__ == "__main__":
    unittest.main()
