import unittest
from unittest import mock

from autopilot import brief, config, island, plot, viewers

ARC = dict(title="Crow invasion", threat="Crows are coming.", signs=["feathers", "shadows", "a drum"], weakness="tickling",
           stakes="the farm", reward="a crown", defences=[])


def comment(i, text, user="Fox", **k):
    return {"id": f"c{i}", "text": text, "user": user, "user_id": f"u{i}", "likes": 0, "own": False, **k}


def passes(names, comments):  # a screener that likes everything the local rules allow
    return ({i for i, n in enumerate(names) if viewers._allowed(n)},
            {i: viewers.CommentCheck(index=i, safe=True, idea=True) for i, c in enumerate(comments) if viewers._allowed(c["text"])})


class Gather(unittest.TestCase):
    def gather(self, subs, threads, ser=None, screen=passes, never=()):
        videos = [{"status": "scheduled", "n": n} for n in range(len(threads))]
        with mock.patch.object(viewers.direct, "subscribers", return_value=subs), \
             mock.patch.object(viewers.engage, "comments", side_effect=lambda _, v: threads[v["n"]]), \
             mock.patch.object(viewers, "screen", side_effect=screen):
            return viewers.gather(mock.Mock(series={"never_name": [config.private_id(n) for n in never]}), videos, ser or {})

    def test_subscribers_join_once_and_leave_when_they_unsubscribe(self):
        subs = [{"id": "a", "title": "Maple", "handle": "maplefox"}, {"id": "b", "title": "Nova", "handle": ""}]
        first = self.gather(subs, [])
        self.assertEqual(first["new"], ["a", "b"])
        second = self.gather(subs[:1], [], {"people": first["people"]})
        self.assertEqual((second["new"], list(second["people"])), ([], ["a"]))

    def test_names_survive_when_youtube_is_down(self):
        people = {"a": {"name": "Maple", "raw": "maple", "via": "subscriber"}}
        self.assertEqual(self.gather(None, [], {"people": people})["people"], people)

    def test_private_subscribers_can_ask_to_be_added(self):
        got = self.gather([], [[comment(1, "Add me!", "kiwi.kat"), comment(2, "nice")]])
        self.assertEqual([p["name"] for p in got["people"].values()], ["kiwi.kat"])
        self.assertNotIn("c1", [c["id"] for c in got["ideas"]])

    def test_other_platforms_bring_ideas_but_never_villagers_or_names(self):
        insta = [comment(1, "add me", "insta_kat", platform="instagram"), comment(2, "a volcano", "insta_kat", platform="instagram")]
        got = self.gather([], [insta + [comment(3, "add me", "tube_kat", platform="youtube")]])
        self.assertEqual([p["name"] for p in got["people"].values()], ["tube_kat"])
        self.assertEqual([(c["text"], c["user"]) for c in got["ideas"]], [("a volcano", "a viewer")])
        with mock.patch.object(viewers.direct, "_yt_token", return_value=None), mock.patch.object(viewers.direct.zernio, "enabled", return_value=True), \
             mock.patch.object(viewers.direct.zernio, "followers", return_value=50):
            self.assertIsNone(viewers.direct.follower_count(mock.Mock(series={})))
            self.assertEqual(viewers.direct.follower_count(mock.Mock(series={"villagers_from": ["instagram"]})), 50)

    def test_the_saved_brief_leaves_out_people_who_asked_not_to_be_named(self):
        niche = mock.Mock(slug="t", series={"never_name": [config.private_id("maplefox"), config.private_id("UCsecret")]})
        with mock.patch.object(brief.state, "load", return_value={"videos": [{"id": "v", "status": "posted"}]}), \
             mock.patch.object(brief.engage, "comments", return_value=[comment(1, "a volcano", "MapleFox"), comment(2, "hi", "kiwi")]), \
             mock.patch.object(brief.direct, "subscribers", return_value=[{"id": "UCsecret", "title": "Real Name", "handle": "x"}, {"id": "b", "title": "", "handle": "ok"}]):
            got = brief.collect(niche)
        self.assertEqual([c["user"] for c in got["comments"]["v"]], ["", "kiwi"])
        self.assertEqual([c["user_id"] for c in got["comments"]["v"]], ["", "u2"])
        self.assertEqual([s["id"] for s in got["subscribers"]], ["b"])

    def test_rude_names_get_no_label_and_rude_comments_are_dropped(self):
        got = self.gather([{"id": "a", "title": "", "handle": "sh1t_lord"}], [[comment(1, "call me on 555 123 4567"), comment(2, "a volcano")]])
        self.assertEqual((got["people"]["a"]["name"], got["new"]), ("", []))
        self.assertEqual([c["id"] for c in got["ideas"]], ["c2"])

    def test_people_who_asked_not_to_be_named_never_are(self):
        subs = [{"id": "a", "title": "Maple", "handle": "MapleFox"}, {"id": "b", "title": "Nova", "handle": "nova"}]
        old = {"a": {"name": "MapleFox", "raw": "MapleFox", "via": "subscriber"}}
        got = self.gather(subs, [[comment(1, "a volcano", "maplefox"), comment(2, "add me", "maplefox")]], {"people": old}, never=["maplefox"])
        self.assertEqual((list(got["people"]), got["new"]), (["b"], ["b"]))
        self.assertEqual([(c["id"], c["user"]) for c in got["ideas"]], [("c1", "a viewer")])  # the idea still counts
        by_id = self.gather(subs, [], never=["a"])
        self.assertEqual(list(by_id["people"]), ["b"])

    def test_used_and_own_comments_are_skipped(self):
        got = self.gather([], [[comment(1, "old idea")], [comment(2, "A or B?", own=True), comment(3, "used one")]], {"used_comments": ["c3"]})
        self.assertEqual([c["id"] for c in got["ideas"]], ["c1"])

    def test_unscreened_means_unsafe(self):
        with mock.patch.object(viewers.llm, "structured", return_value=viewers.Screening(safe_names=[], comments=[])):
            self.assertEqual(viewers.screen(["Fox"], [comment(1, "a volcano")]), (set(), {}))

    def test_names(self):
        self.assertEqual(viewers.display_name("JohnSmith-k3x"), "JohnSmith")
        self.assertEqual(viewers.display_name("mary-ann"), "mary-ann")
        self.assertEqual(viewers.spoken("Nova_Reads42"), "Nova Reads")
        self.assertEqual(viewers.welcome(["A1", "Bo", "Cy", "Di", "Ed"]).split(", ")[-1], "Cy and 2 more!")


class Plot(unittest.TestCase):
    def test_plot_counts_down_attacks_and_starts_over(self):
        ser, seen = {}, []
        with mock.patch.object(plot.llm, "structured", return_value=plot.Plot(**{k: v for k, v in ARC.items() if k != "defences"})) as made:
            for _ in range(9):
                ser["plot"] = plot.current(ser, "x", "", "", "")
                ser.setdefault("past_plots", []).append("Crow invasion")
                self.assertNotIn("{", plot.brief(ser["plot"]))
                seen.append((plot.countdown(ser["plot"]) or ("over",))[0])
        self.assertEqual(seen, [f"Crow invasion in {n} days" for n in (6, 5, 4, 3, 2)] + ["Crow invasion in 1 day", "Crow invasion is here!", "over",
                                "Crow invasion in 6 days"])
        first, second = (c.args[1] for c in made.call_args_list)
        self.assertIn(plot.FIRST_THREAT, first)
        self.assertNotIn(plot.FIRST_THREAT, second)
        self.assertEqual(made.call_count, 2)

    def test_with_a_daily_story_the_countdown_matches_the_day_number(self):
        ser, seen = {"plot": {**ARC, "step": 7}}, []  # the crow plot from before stories goes on as announced
        with mock.patch.object(plot.llm, "structured", return_value=plot.Plot(**{k: v for k, v in ARC.items() if k != "defences"})):
            for _ in range(7):
                ser["plot"] = plot.current(ser, "x", "", "", "", pace=2)
                self.assertNotIn("{", plot.brief(ser["plot"]))
                seen.append((plot.countdown(ser["plot"]) or ("over",))[0])
        self.assertEqual(seen, ["over"] + [f"Crow invasion in {n} days" for n in (8, 6, 4, 2)] + ["Crow invasion is here!", "over"])


class Story(unittest.TestCase):
    def story(self, plot_now, slot="10:00"):
        when = mock.Mock(strftime=lambda f: slot)
        with mock.patch.object(island.publish, "next_slot", return_value=when):
            return island._is_story(mock.Mock(series={"story_slot": "10:00"}), {"videos": []}, {"plot": plot_now})

    def test_stories_start_after_the_crow_attack_and_only_at_their_slot(self):
        self.assertFalse(self.story({"step": 6}))
        self.assertTrue(self.story({"step": 8}))
        self.assertTrue(self.story({"step": 2, "pace": 2}))
        self.assertFalse(self.story({"step": 8}, slot="15:00"))

    def test_a_story_leaves_plot_and_comments_alone_but_welcomes_villagers(self):
        beats = [dict(narration="one two three", shot="push", event="build", build="house")] * 8
        saved = {"videos": [], "series": {"episode": 2, "story": [], "plot": {**ARC, "step": 8}, "used_comments": ["old"]}}
        ep = island.WorldEpisode(scenes=beats, title="t", description="d", hashtags=[], question="What should we build?", summary="s")
        crowd = {"votes": [], "ideas": [comment(1, "a volcano")], "people": {"m": {"name": "Maple", "raw": "m", "via": "subscriber"}}, "new": ["m"]}
        with mock.patch.object(island.state, "load", return_value=saved), mock.patch.object(island.state, "save"), \
             mock.patch.object(island, "_is_story", return_value=True), mock.patch.object(island.viewers, "gather", return_value=crowd), \
             mock.patch.object(island.llm, "structured", return_value=ep) as asked:
            niche = mock.Mock(slug="x", series={}, hashtags=[])
            got, ideas = island.write_episode(niche)
            island.commit(niche, got, {"day": 3, "coins": 1})
        self.assertIn("STANDALONE STORY", asked.call_args.args[0])
        self.assertNotIn("a volcano", asked.call_args.args[1])
        self.assertEqual((ideas, got.plot, got.used_comments), ([], None, []))
        self.assertEqual((saved["series"]["plot"]["step"], saved["series"]["used_comments"]), (8, ["old"]))
        self.assertEqual(list(saved["series"]["people"]), ["m"])
        said = [b.narration for b in got.scenes]
        self.assertIn("Welcome to the village, Maple!", said)
        self.assertEqual(said.index(island.RULES[0][0]), len(said) - 2)


class Episode(unittest.TestCase):
    def write(self, scenes, ideas, new=(), question="How do we stop the crows?"):
        ep = island.WorldEpisode(scenes=scenes, title="t", description="d", hashtags=[], question=question, summary="s")
        crowd = {"votes": [comment(9, "B")], "ideas": ideas, "people": {n: {"name": n, "raw": n, "via": "subscriber"} for n in new}, "new": list(new)}
        blueprint = island.designer.Blueprint(name="thing", size="small", parts=[])
        with mock.patch.object(island.state, "load", return_value={"videos": [], "series": {"episode": 2, "choice": ["Wall", "Fan"], "plot": {**ARC, "step": 1}}}), \
             mock.patch.object(island.viewers, "gather", return_value=crowd), mock.patch.object(island.llm, "structured", return_value=ep), \
             mock.patch.object(island.designer, "design", side_effect=lambda asks: [blueprint] * len(asks)):
            return island.write_episode(mock.Mock(slug="x", series={}, hashtags=[]))[0]

    def scenes(self, **top):
        return [dict(narration="one two three", shot="pan", event="build", build="house", **top)] + [dict(narration="one two three", shot="pan", event="cheer")] * 7

    def test_top_comment_is_built_even_if_the_writer_forgets(self):
        ep = self.write(self.scenes(), [comment(1, "a volcano", "Fox")])
        self.assertTrue(any(b.from_comment == 0 and b.event == "build" and b.by == "Fox" for b in ep.scenes))
        self.assertEqual(ep.used_comments, ["c1"])

    def test_welcome_comes_early_and_the_question_last(self):
        ep = self.write(self.scenes(from_comment=0), [comment(1, "a house")], ["Maple"])
        said = [b.narration for b in ep.scenes]
        built, join = island.RULES[0]
        self.assertEqual(said[said.index(join) - 1], "Welcome to the village, Maple!")
        self.assertLess(said.index(join), said.index(built))
        self.assertEqual(said.index(built), len(said) - 4)
        world = {"size": 0.5, "coins": 5, "day": 0, "villagers": 6, "buildings": [], "next_id": 1, "water": None}
        after, _ = island._apply(world, ep)
        self.assertEqual((ep.scenes[-4].target, after["buildings"][0]["by"]), ("b1", "Fox"))

    def test_weak_openings_are_sent_back(self):
        def problems(*said, title="On this island, toast is money", **first):
            beats = [dict(narration=n, shot="pan", event="build", build="house") for n in said]
            beats[0] |= first
            ep = island.WorldEpisode(scenes=beats, title=title, description="d", hashtags=[], question="What should scare the crows?", summary="s")
            return " ".join(island._problems(ep, []))
        good = ["The toaster just sneezed.", "On this island, toast is money.", "Pip buys a boat."]
        self.assertEqual(problems(*good * 2, shot="push", event="crumble"), "")
        self.assertEqual(problems(*good * 2, shot="push", act="shake", mood="scared"), "")
        self.assertIn("trouble", problems(*good * 2, shot="push"))
        self.assertIn("title", problems(*good * 2, title="Our laser needs a hamster wheel", shot="push", event="crumble"))
        self.assertIn("beat 1", problems(*good * 2, shot="flyin"))
        self.assertIn("beat 1", problems(*good * 2, shot="push", event="none"))
        self.assertIn("strange rule", problems(*good[:1] * 6, shot="push", event="crumble"))
        self.assertIn("nobody", problems(*good * 2, "Nobody sent an idea yesterday.", shot="push", event="crumble"))

    def test_a_building_lost_in_the_same_episode_is_still_shown(self):
        beats = [dict(narration="A spoon made us rich.", shot="closeup", event="build", build="house"), dict(narration="It shines.", shot="pan", target="b1"),
                 dict(narration="Stolen!", shot="closeup", event="remove", remove_id="b1"), dict(narration="Pip stares.", shot="pip")]
        ep = island.WorldEpisode(scenes=beats, title="t", description="d", hashtags=[], question="What now?", summary="s")
        world = {"size": 0.5, "coins": 5, "day": 0, "villagers": 6, "buildings": [], "next_id": 1, "water": None}
        after, per_beat = island._apply(world, ep)
        spec = island.build_spec(mock.Mock(slug="x"), {**world, "_built": [s["built"] for s in per_beat if s["built"]]}, ep, [(k * 5, k * 5 + 5) for k in range(4)], 0)
        self.assertEqual(after["buildings"], [])
        self.assertEqual([(e["type"], (e.get("building") or e)["id"]) for e in spec["events"]], [("build", "b1"), ("remove", "b1")])
        self.assertEqual((spec["shots"][0]["camera"], spec["shots"][0]["target"]), ("closeup", "b1"))
        cameras = [s["camera"] for s in spec["shots"]]
        self.assertTrue(all(a != b for a, b in zip(cameras, cameras[1:])), cameras)

    def test_the_comment_card_stays_off_the_opening_shot(self):
        for first in (0, 1, 4):
            ep = self.write(self.scenes(), [])
            for i, b in enumerate(ep.scenes):
                b.from_comment = 0 if i >= first else -1
            ep.featured_comment = 0
            self.assertEqual(island._card_beat(ep), max(1, first))

    def test_every_text_asks_the_same_open_question(self):
        ep = self.write(self.scenes(), [])
        for text in (ep.scenes[-1].narration, ep.description, ep.pinned_comment):
            self.assertIn("How do we stop the crows?", text)

    def test_a_or_b_is_never_offered(self):
        for q in ("Should we build a wall or a fan?", "Do we fight?", "A: wall, B: fan?", ""):
            self.assertEqual(self.write(self.scenes(), [], question=q).question, island.FALLBACK_QUESTION)

    def test_most_liked_comes_first_across_pages(self):
        def thread(i, likes):
            return {"snippet": {"channelId": "me", "topLevelComment": {"id": f"c{i}", "snippet": {"textDisplay": f"idea {i}", "likeCount": likes}}}}
        pages = [{"items": [thread(1, 2), thread(2, 0)], "nextPageToken": "n"}, {"items": [thread(3, 9)]}]
        answers = [mock.Mock(status_code=200, json=mock.Mock(return_value=p)) for p in pages]
        with mock.patch.object(viewers.direct, "_yt_token", return_value="t"), mock.patch.object(viewers.direct.requests, "get", side_effect=answers), \
             mock.patch.object(viewers.engage, "env", return_value=None):
            got = viewers.engage.comments(None, {"post_ids": {"youtube": "v"}})
        self.assertEqual([c["id"] for c in got], ["c3", "c1", "c2"])

    def test_votes_count_as_defences(self):
        self.assertIn("Fan", self.write(self.scenes(), []).plot["defences"])


if __name__ == "__main__":
    unittest.main()
