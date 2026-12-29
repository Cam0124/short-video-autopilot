"""Command line entry point.

  python -m autopilot produce --niche ai-tools          make one video (and post it if past review period)
  python -m autopilot produce --niche ai-tools --script-file s.json   render from a ready script
  python -m autopilot publish --niche ai-tools --video out/.../final.mp4 --script out/.../script.json
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from dataclasses import asdict
from datetime import date, datetime, timezone
from pathlib import Path

from . import assemble, engage, island, publish, rivals, script as scriptmod, series, state, stats, topics, voice
from .config import OUT_DIR, all_niches, load_niche


def needs_review(niche) -> bool:
    if not niche.review_until:
        return False
    return date.today() <= date.fromisoformat(niche.review_until)


def produce(args) -> int:
    niche = load_niche(args.niche)
    video_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    workdir = OUT_DIR / niche.slug / video_id
    workdir.mkdir(parents=True, exist_ok=True)

    if niche.format == "series" and niche.series.get("renderer") == "world3d":
        return produce_world(args, niche, video_id, workdir)
    if args.prepare:
        return 0  # only the 3D episodes are made in steps
    overlays = None
    if niche.format == "series":
        if args.script_file:
            vs = series.Episode.model_validate_json(Path(args.script_file).read_text())
        else:
            vs, _ = series.write_episode(niche)
        overlays = lambda total, ep=vs: series.overlay_events(niche, ep, total)
        if vs.scenes[-1].visual == "card":  # the A/B overlay is the headline of the last card
            vs.scenes[-1].on_screen_text = " "
    elif args.script_file:
        vs = scriptmod.load(Path(args.script_file))
    else:
        cands = topics.gather(niche)
        print(f"[produce] {len(cands)} topic candidates")
        vs = scriptmod.write_script(niche, cands, state.covered_titles(niche.slug))
    scriptmod.save(vs, workdir / "script.json")
    print("[produce] script ready")  # run logs can be public before the episode is, so no titles or script text in them

    narration = scriptmod.full_narration(vs)
    words = voice.synthesize(narration, niche.voice_id, workdir / "voice.mp3", niche.kokoro_voice, niche.kokoro_speed, niche.gemini_voice)
    final = assemble.build_video(niche, vs, words, workdir / "voice.mp3", workdir, overlays)
    if niche.format == "series":
        series.commit_episode(niche, vs)

    return finish(args, niche, vs, final, video_id, workdir)


def produce_world(args, niche, video_id, workdir) -> int:
    """The whole episode in one go, or in two steps with the slow 3D part in between, spread over several machines (make.yml):
    --prepare writes the episode and the voice and saves them with world.json; --finish picks up from there and the rendered parts."""
    if args.finish:
        pack = Path(args.finish)
        plan = json.loads((pack / "plan.json").read_text())
        ep, comments = island.DesignedEpisode.model_validate_json((pack / "episode.json").read_text()), plan["comments"]
        video_id, words = plan["video_id"], [voice.Word(**w) for w in plan["words"]]
        workdir = OUT_DIR / niche.slug / video_id
        workdir.mkdir(parents=True, exist_ok=True)
        shutil.copy(pack / "voice.mp3", workdir / "voice.mp3")
        parts = sorted(pack.glob("part-*.mp4"), key=lambda p: int(p.stem.split("-")[1]))
        final, world_after = island.produce(niche, ep, words, workdir / "voice.mp3", workdir, comments, followers=plan["followers"],
                                            world_mp4=island.join(parts, workdir / "world.mp4"))
        return wrap_up(args, niche, ep, final, world_after, video_id, workdir)
    ep = comments = None
    if args.script_file:
        try:
            raw = json.loads(Path(args.script_file).read_text())
            comments = raw.pop("_demo_comments", None)
            if args.backup and raw.get("_niche", niche.slug) != niche.slug:
                raise ValueError("it is for another island")
            ep = island.DesignedEpisode.model_validate({k: v for k, v in raw.items() if not k.startswith("_")})
            if args.backup and ep.topic != island.next_day(niche):
                raise ValueError(f"it is for {ep.topic}, not {island.next_day(niche)}")
        except ValueError as exc:
            if not args.backup:
                raise
            print(f"[produce] can't use the ready script: {exc}")
            ep = None
    if ep is None:
        ep, comments = island.write_episode(niche)
    print(f"[produce] episode ready: {ep.topic}")  # run logs can be public before the episode is, so no titles or script text in them
    words = voice.synthesize(scriptmod.full_narration(ep), niche.voice_id, workdir / "voice.mp3", niche.kokoro_voice, niche.kokoro_speed,
                             niche.gemini_voice, max_seconds=45 if getattr(ep, "short", False) else 70)
    if args.prepare:
        pack = Path(args.prepare)
        pack.mkdir(parents=True, exist_ok=True)
        plan = {"video_id": video_id, "comments": comments, "words": [asdict(w) for w in words], "followers": island.follower_count(niche)}
        (pack / "plan.json").write_text(json.dumps(plan))
        (pack / "episode.json").write_text(ep.model_dump_json())
        shutil.copy(workdir / "voice.mp3", pack / "voice.mp3")
        island.produce(niche, ep, words, workdir / "voice.mp3", workdir, comments, followers=plan["followers"], plan=pack / "world.json")
        return 0
    final, world_after = island.produce(niche, ep, words, workdir / "voice.mp3", workdir, comments,
                                        followers=0 if args.no_publish else None)
    return wrap_up(args, niche, ep, final, world_after, video_id, workdir)


def wrap_up(args, niche, ep, final, world_after, video_id, workdir) -> int:
    scriptmod.save(ep, workdir / "script.json")
    if not args.no_publish:
        island.commit(niche, ep, world_after)
    return finish(args, niche, ep, final, video_id, workdir)


def finish(args, niche, vs, final, video_id, workdir) -> int:
    seconds = voice.duration(final)
    review = needs_review(niche) and not args.auto_post
    print(f"[produce] video: {final} ({seconds:.1f}s)")
    status = "pending_review" if review else "scheduled"
    result = None
    if not review and not args.no_publish:
        result = publish.publish(niche, vs, final, publish.next_slot(niche, _taken_slots(niche.slug), late=True))
    elif args.no_publish:
        status = "rendered"
    state.record(niche.slug, video_id, vs.topic, vs.title, status, _post_refs(result))

    meta = {
        "niche": niche.slug, "niche_name": niche.name, "id": video_id, "status": status,
        "title": vs.title, "topic": vs.topic, "seconds": round(seconds, 1),
        "video": str(final.relative_to(OUT_DIR.parent)), "script": str((workdir / "script.json").relative_to(OUT_DIR.parent)),
        "fact_check_notes": vs.fact_check_notes, "sources": vs.sources, "publish_result": result,
    }
    (workdir / "meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta))
    return 0


def _post_refs(result) -> dict:
    """What engage.py needs later to find each post's comments."""
    if not result:
        return {}
    if result.get("mode") == "direct":
        return {"post_ids": {p: r["post_id"] for p, r in result.get("results", {}).items() if isinstance(r, dict) and r.get("post_id")}}
    return {k: result[k] for k in ("job_id", "request_id") if result.get(k)}


def _taken_slots(slug: str) -> list[str]:
    return [v.get("slot", "") for v in state.load(slug)["videos"]]


def do_publish(args) -> int:
    niche = load_niche(args.niche)
    raw = Path(args.script).read_text()
    if niche.format == "series" and niche.series.get("renderer") == "world3d":
        vs = island.WorldEpisode.model_validate_json(raw)
    elif niche.format == "series":
        vs = series.Episode.model_validate_json(raw)
    else:
        vs = scriptmod.VideoScript.model_validate_json(raw)
    when = None if args.now else publish.next_slot(niche, _taken_slots(niche.slug), late=True)
    result = publish.publish(niche, vs, Path(args.video), when)
    if args.id:
        state.set_status(niche.slug, args.id, "scheduled", _post_refs(result))
    print(json.dumps({"scheduled_for": when.isoformat() if when else "now", "result": result}, default=str))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="autopilot")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("produce")
    a.add_argument("--niche", required=True, choices=all_niches())
    a.add_argument("--script-file")
    a.add_argument("--no-publish", action="store_true", help="render only")
    a.add_argument("--backup", action="store_true", help="write a new episode if the ready script is for another day")
    a.add_argument("--prepare", metavar="FOLDER", help="3D episodes: stop before rendering and save everything there")
    a.add_argument("--finish", metavar="FOLDER", help="3D episodes: carry on from --prepare, with the rendered part-N.mp4 files there")
    a.add_argument("--auto-post", action="store_true", help="skip the review period")
    b = sub.add_parser("publish")
    b.add_argument("--niche", required=True, choices=all_niches())
    b.add_argument("--video", required=True)
    b.add_argument("--script", required=True)
    b.add_argument("--id")
    b.add_argument("--now", action="store_true")
    e = sub.add_parser("engage", help="reply to new comments")
    e.add_argument("--niche", required=True, choices=all_niches())
    e.add_argument("--drafts", help="ready script whose _replies are sent instead of writing new ones")
    s = sub.add_parser("stats", help="record video performance and print a report")
    s.add_argument("--niche", required=True, choices=all_niches())
    r = sub.add_parser("rivals", help="find the best recent Shorts from similar channels")
    r.add_argument("--niche", required=True, choices=all_niches())
    args = p.parse_args(argv)
    if args.cmd == "rivals":
        niche = load_niche(args.niche)
        print(rivals.report(niche, rivals.collect(niche)))
        return 0
    if args.cmd == "stats":
        niche = load_niche(args.niche)
        print(stats.report(niche, stats.collect(niche)))
        return 0
    if args.cmd == "engage":
        drafts = json.loads(Path(args.drafts).read_text()).get("_replies") if args.drafts else None
        print(f"[engage] sent {engage.reply_round(load_niche(args.niche), drafts=drafts)} replies")
        return 0
    return produce(args) if args.cmd == "produce" else do_publish(args)


if __name__ == "__main__":
    sys.exit(main())
