import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

from autopilot import shows, stats

NOW = datetime(2027, 1, 10, tzinfo=timezone.utc)


def video(age_hours, *points):
    born = NOW - timedelta(hours=age_hours)
    return {"title": "t", "published": born.isoformat(), "snapshots": [
        {"at": (born + timedelta(hours=h)).isoformat(), "views": n, "likes": 0, "comments": 0} for h, n in points]}


class Shows(unittest.TestCase):
    def setUp(self):
        mock.patch.object(stats, "load", side_effect=lambda slug: {"channel": [], "videos": {}}).start()
        self.addCleanup(mock.patch.stopall)

    def test_views_at_the_same_age(self):
        v = video(60, (3, 30), (9, 90), (22, 200), (28, 260), (52, 500))
        self.assertEqual(shows.views_at(v, 6), 60)
        self.assertEqual(shows.views_at(v, 24), 220)
        self.assertEqual(shows.views_at(v, 48), 460)
        self.assertIsNone(shows.views_at(video(60, (30, 100)), 24))   # nothing close enough to tell
        self.assertIsNone(shows.views_at(video(5, (3, 30)), 6))       # not that old yet

    def test_old_videos_are_written_down_once_a_day(self):
        self.assertTrue(stats.due(video(24, (23, 1)), NOW))
        self.assertFalse(stats.due(video(200, (190, 1)), NOW))
        self.assertTrue(stats.due(video(200, (170, 1)), NOW))

    def test_unposted_videos_stay_out(self):
        item = lambda i, status: {"id": i, "snippet": {"title": i, "publishedAt": "2027-01-09T00:00:00Z"}, "statistics": {"viewCount": "7"}, "status": {"privacyStatus": status}}
        replies = {"channels": [{"snippet": {"title": "The Why Department"}, "statistics": {}, "contentDetails": {"relatedPlaylists": {"uploads": "u"}}}],
                   "playlistItems": [{"contentDetails": {"videoId": "a"}}], "videos": [item("out", "public"), item("secret", "private")]}
        with mock.patch.object(shows, "_why_token", return_value="t"), mock.patch.object(stats, "_get", side_effect=lambda t, r, **k: replies[r]):
            self.assertEqual(list(shows.why_department(NOW)["videos"]), ["out"])
            replies["channels"][0]["snippet"]["title"] = "Another"
            self.assertRaises(RuntimeError, shows.why_department, NOW)

    def test_only_the_named_account_is_read(self):
        niche = SimpleNamespace(slug="n", zernio_accounts={"facebook": "My Island"})
        asked = []

        def call(n, method, path, **kw):
            asked.append(kw.get("params"))
            return {"/accounts/follower-stats": {"accounts": [{"currentFollowers": 4}]},
                    "/analytics": {"posts": [*({"_id": f"s{t}", "content": t, "publishedAt": "2027-01-09T00:00:00Z", "analytics": {"views": 9}} for t in ("Story: Day 1", "")), {"_id": "p", "content": "Day 1\nmore", "publishedAt": "2027-01-09T00:00:00Z", "analytics": {"views": 5, "likes": 1, "igReelsAvgWatchTime": 2147, "retentionCurve": {"10": 0.2, "0": 1, "2": 0.9}}}]}}[path]
        found = [{"_id": "x", "platform": "facebook", "displayName": "Someone"}, {"_id": "ok", "platform": "facebook", "displayName": "My Island"}]
        with mock.patch.object(shows.zernio, "accounts", return_value=found), mock.patch.object(shows.zernio, "_call", side_effect=call), \
                mock.patch.object(shows.zernio, "_json", side_effect=lambda r: r):
            got = shows.social(niche, "facebook", NOW)
            self.assertEqual((got["channel"][0]["subscribers"], got["videos"]["p"]["title"], got["videos"]["p"]["snapshots"][0]["views"]), (4, "Day 1", 5))
            self.assertEqual(list(got["videos"]), ["p"])
            self.assertEqual((got["videos"]["p"]["watched_seconds"], got["videos"]["p"]["still_watching"]), (2.1, [1, 0.9, 0.2]))
            self.assertNotIn("x", str([a.get("accountId") or a.get("accountIds") for a in asked]))
            niche.zernio_accounts["facebook"] = "Gone"
            self.assertRaises(RuntimeError, shows.social, niche, "facebook", NOW)

    def test_the_page_total_comes_from_meta(self):
        replies = {"/accounts/follower-stats": {"accounts": [{"currentFollowers": 0}]}, "/analytics": {"posts": []},
                   "/analytics/facebook/page-insights": {"metrics": {"page_media_view": {"total": 7030}, "page_follows": {"total": 2}}}}
        with mock.patch.object(shows.zernio, "accounts", return_value=[{"_id": "w", "platform": "facebook", "displayName": "The Why Department"}]), \
                mock.patch.object(shows.zernio, "_call", side_effect=lambda n, m, path, **kw: replies[path]), mock.patch.object(shows.zernio, "_json", side_effect=lambda r: r):
            got = shows.page_views(NOW)["channel"]
        self.assertEqual([(c["views"], c["subscribers"], c["video_views"]) for c in got], [(7030, 2, 0)])


if __name__ == "__main__":
    unittest.main()
