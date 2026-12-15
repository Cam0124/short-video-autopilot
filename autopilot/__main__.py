"""Command line entry point.

  python -m autopilot produce --niche ai-tools          make one video (and post it if past review period)
  python -m autopilot produce --niche ai-tools --script-file s.json   render from a ready script
  python -m autopilot publish --niche ai-tools --video out/.../final.mp4 --script out/.../script.json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from . import assemble, publish, script as scriptmod, state, topics, voice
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

    if args.script_file:
        vs = scriptmod.load(Path(args.script_file))
    else:
        cands = topics.gather(niche)
        print(f"[produce] {len(cands)} topic candidates")
        vs = scriptmod.write_script(niche, cands, state.covered_titles(niche.slug))
    scriptmod.save(vs, workdir / "script.json")
    print(f"[produce] script: {vs.title}")

    narration = scriptmod.full_narration(vs)
    words = voice.synthesize(narration, niche.voice_id, workdir / "voice.mp3")
    final = assemble.build_video(niche, vs, words, workdir / "voice.mp3", workdir)
    seconds = voice.duration(final)
    print(f"[produce] video: {final} ({seconds:.1f}s)")

    review = needs_review(niche) and not args.auto_post
    status = "pending_review" if review else "scheduled"
    result = None
    if not review and not args.no_publish:
        result = publish.publish(niche, vs, final, publish.next_slot(niche, _taken_slots(niche.slug)))
    elif args.no_publish:
        status = "rendered"
    state.record(niche.slug, video_id, vs.topic, vs.title, status)

    meta = {
        "niche": niche.slug, "niche_name": niche.name, "id": video_id, "status": status,
        "title": vs.title, "topic": vs.topic, "seconds": round(seconds, 1),
        "video": str(final.relative_to(OUT_DIR.parent)), "script": str((workdir / "script.json").relative_to(OUT_DIR.parent)),
        "fact_check_notes": vs.fact_check_notes, "sources": vs.sources, "publish_result": result,
    }
    (workdir / "meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta))
    return 0


def _taken_slots(slug: str) -> list[str]:
    return [v.get("slot", "") for v in state.load(slug)["videos"]]


def do_publish(args) -> int:
    niche = load_niche(args.niche)
    vs = scriptmod.load(Path(args.script))
    when = None if args.now else publish.next_slot(niche, _taken_slots(niche.slug))
    result = publish.publish(niche, vs, Path(args.video), when)
    if args.id:
        state.set_status(niche.slug, args.id, "scheduled")
    print(json.dumps({"scheduled_for": when.isoformat() if when else "now", "result": result}, default=str))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="autopilot")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("produce")
    a.add_argument("--niche", required=True, choices=all_niches())
    a.add_argument("--script-file")
    a.add_argument("--no-publish", action="store_true", help="render only")
    a.add_argument("--auto-post", action="store_true", help="skip the review period")
    b = sub.add_parser("publish")
    b.add_argument("--niche", required=True, choices=all_niches())
    b.add_argument("--video", required=True)
    b.add_argument("--script", required=True)
    b.add_argument("--id")
    b.add_argument("--now", action="store_true")
    args = p.parse_args(argv)
    return produce(args) if args.cmd == "produce" else do_publish(args)


if __name__ == "__main__":
    sys.exit(main())
