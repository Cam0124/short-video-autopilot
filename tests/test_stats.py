import unittest
from datetime import datetime, timedelta, timezone

from autopilot import stats

T0 = datetime(2027, 1, 1, tzinfo=timezone.utc)


def data(views, age=3):
    videos = {}
    for i, n in enumerate(views):
        pub = T0 + timedelta(days=i)
        videos[str(i)] = {"title": "t", "published": pub.isoformat().replace("+00:00", "Z"), "snapshots": [
            {"at": (pub + timedelta(days=1)).isoformat(), "views": 1, "likes": 0, "comments": 0},
            {"at": (pub + timedelta(days=age)).isoformat(), "views": n, "likes": 0, "comments": 0},
            {"at": (pub + timedelta(days=age + 20)).isoformat(), "views": n + 99999, "likes": 0, "comments": 0}][:3 if age >= 3 else 2]}
    return {"channel": [], "videos": videos}


class Verdict(unittest.TestCase):
    def check(self, expected, views, **kw):
        self.assertEqual(stats.verdict(data(views, **kw))[0], expected)

    def test_verdicts(self):
        self.check("too_early", [])
        self.check("too_early", [5] * 9)
        self.check("too_early", [5] * 30, age=2)
        self.check("improve", [5] * 19)
        self.check("change", [5] * 20)
        self.check("improve", [50] * 10 + [200] * 10)
        self.check("improve", [50] * 19 + [2500])
        self.check("keep", [50] * 19 + [10000])
        self.check("keep", [1000] * 10)


if __name__ == "__main__":
    unittest.main()
