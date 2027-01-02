import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from zoneinfo import ZoneInfo

from autopilot import direct, engage, island, zernio

NICHE = SimpleNamespace(slug="t", platforms=["instagram", "facebook"], format="series", series={},
                        zernio_accounts={"instagram": "@my_island", "facebook": "My Island"})
ACCOUNTS = {"accounts": [
    {"_id": "me", "platform": "instagram", "username": "personal", "isActive": True},
    {"_id": "ig", "platform": "instagram", "username": "my_island", "isActive": True},
    {"_id": "fb", "platform": "facebook", "username": "98765123", "displayName": "My Island", "isActive": True}]}
WHEN = datetime(2026, 12, 24, 10, tzinfo=ZoneInfo("America/Denver"))


class Reply(SimpleNamespace):
    ok = property(lambda self: self.status_code < 400)
    json = lambda self: self.body
    text = property(lambda self: str(self.body))
    raise_for_status = lambda self: None


class Zernio(unittest.TestCase):
    def setUp(self):
        self.sent, self.post_reply = [], Reply(status_code=201, body={"post": {"_id": "p1", "status": "scheduled"}})
        for p in (mock.patch.object(zernio, "niche_env", return_value="key"), mock.patch.object(zernio.requests, "request", self.answer),
                  mock.patch.object(zernio.requests, "put", return_value=Reply(status_code=200, body={}))):
            p.start()
            self.addCleanup(p.stop)
        self.video = Path(tempfile.mkstemp(suffix=".mp4")[1])
        self.addCleanup(self.video.unlink)

    def answer(self, method, url, **kw):
        path = url.removeprefix(zernio.API)
        if path == "/accounts":
            return Reply(status_code=200, body=ACCOUNTS)
        if path == "/media/presign":
            return Reply(status_code=200, body={"uploadUrl": "u", "publicUrl": "https://x/v.mp4"})
        self.sent.append((method, path, kw))
        return self.post_reply

    def publish(self, seconds=70):
        ep = SimpleNamespace(title="Boom", topic="Day 7", hashtags=[], pinned_comment=f"Go! {island.ADD_ME_PINNED}")
        with mock.patch("autopilot.voice.duration", return_value=seconds):
            return direct.publish(NICHE, self.video, ep, f"Hi\n\n{island.RULES_TEXT}", WHEN)

    def test_schedules_both_on_the_named_accounts(self):
        got = self.publish()
        self.assertEqual({p: r["post_id"] for p, r in got.items()}, {"instagram": "p1", "facebook": "p1"})
        bodies = [kw["json"] for _, _, kw in self.sent]
        self.assertEqual([b["platforms"][0]["accountId"] for b in bodies], ["ig", "fb"])
        self.assertEqual(bodies[0]["scheduledFor"], "2026-12-24T10:00:00-07:00")
        self.assertEqual(bodies[1]["platforms"][0]["platformSpecificData"]["title"], "Day 7: Boom")
        self.assertTrue(bodies[0]["content"].startswith("Day 7: Boom"))
        for b in bodies:
            self.assertNotIn("add me", b["content"] + b["platforms"][0]["platformSpecificData"]["firstComment"])
            self.assertTrue(b["platforms"][0]["platformSpecificData"]["isAiGenerated"])

    def test_a_story_follows_its_post(self):
        post = {"status": "scheduled", "scheduledFor": "2027-01-02T17:00:00Z", "content": "Boom\n\nMore", "mediaItems": [{"url": "v"}],
                "platforms": [{"platform": "facebook", "accountId": {"_id": "fb"}, "platformSpecificData": {"pageId": "page", "contentType": "reel"}}]}
        for state, when in (("scheduled", {"scheduledFor": post["scheduledFor"]}), ("published", {"publishNow": True})):
            self.sent.clear()
            with mock.patch.object(zernio, "story_of", return_value=None), mock.patch.object(zernio, "read", return_value={**post, "status": state}):
                self.assertEqual(zernio.story(NICHE, "p0"), "p1")
            body = self.sent[0][2]["json"]
            self.assertEqual({k: body.get(k) for k in when}, when)
            self.assertEqual(body["platforms"], [{"platform": "facebook", "accountId": "fb", "platformSpecificData": {"contentType": "story", "isAiGenerated": True, "pageId": "page"}}])
        with mock.patch.object(zernio, "story_of", return_value={"_id": "old"}):
            self.assertEqual(zernio.story(NICHE, "p0"), "old")

    def test_a_failed_story_never_stops_the_post(self):
        with mock.patch.object(zernio, "story", side_effect=RuntimeError("no")) as made:
            self.assertEqual(self.publish(seconds=40)["facebook"]["post_id"], "p1")
            made.assert_called_once()
            self.publish(seconds=61)
            made.assert_called_once()

    def test_too_long_for_a_facebook_reel(self):
        self.publish(seconds=95)
        self.assertNotIn("contentType", self.sent[1][2]["json"]["platforms"][0]["platformSpecificData"])

    def test_never_falls_back_to_another_account(self):
        with mock.patch.dict(NICHE.zernio_accounts, instagram="gone"):
            got = self.publish()
        self.assertIn("isn't connected", got["instagram"]["error"])
        self.assertEqual(got["facebook"]["post_id"], "p1")

    def test_a_repeat_is_not_an_error(self):
        self.post_reply = Reply(status_code=409, body={"error": "duplicate", "existingPostId": "old"})
        self.assertEqual(self.publish()["instagram"]["post_id"], "old")

    def test_the_log_never_shows_a_strangers_name(self):
        niche = SimpleNamespace(name="My Island", zernio_accounts=NICHE.zernio_accounts)
        lines = [zernio.shown(niche, a) for a in ACCOUNTS["accounts"]]
        self.assertNotIn("personal", lines[0])
        self.assertIn("my_island", lines[1])
        self.assertNotIn("98765", lines[2])

    def test_only_a_failed_post_is_sent_again(self):
        for before, sent in (("failed", 1), ("published", 0)):
            with mock.patch.object(zernio, "status", return_value=f"{before} x"), mock.patch.object(zernio, "_call", return_value=Reply(status_code=200, body={})) as call:
                zernio.retry(NICHE, "p1")
            self.assertEqual(call.call_count, sent)

    def test_comments(self):
        self.post_reply = Reply(status_code=200, body={"comments": [
            {"id": "1", "message": "add me", "likeCount": 2, "from": {"id": "9", "name": "Jane Doe"}},
            {"id": "2", "message": "ours", "from": {"id": "fb", "name": "My Island", "isOwner": True}}, {"id": "3", "message": "x"}]})
        with mock.patch.object(engage, "env", return_value=None):
            got = engage.comments(NICHE, {"post_ids": {"facebook": "p1"}})
        self.assertEqual([(c["user"], c["user_id"], c["own"], c["likes"]) for c in got],
                         [("Jane", "facebook:9", False, 2), ("My", "facebook:fb", True, 0), ("", "", False, 0)])


if __name__ == "__main__":
    unittest.main()
