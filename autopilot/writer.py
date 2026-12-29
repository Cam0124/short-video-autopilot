"""Lets a Claude session write an episode by answering the same prompts Gemini gets.

  python -m autopilot.writer tiny-island

Runs the normal writing code. At the first prompt without an answer it saves the prompt and stops. Save the answer, run it again,
and it goes on to the next one. When everything is answered, it leaves a packed script for the "Produce videos" run. See WRITING.md."""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone

from . import brief, direct, engage, island, llm, state
from .config import OUT_DIR, load_niche

FRESH = timedelta(hours=2)
INPUT_LIMIT = 60_000  # GitHub takes 65,535 characters of inputs


class Unanswered(BaseException):
    """Not an Exception, so the writing code's own error handling lets it through."""


def pack(script: dict) -> str:
    return base64.b64encode(gzip.compress(json.dumps(script).encode())).decode()


def unpack(text: str) -> dict:
    return json.loads(gzip.decompress(base64.b64decode(text)))


def run(slug: str) -> int:
    niche, desk = load_niche(slug), OUT_DIR / "writer" / slug
    desk.mkdir(parents=True, exist_ok=True)
    news = json.loads(brief.path(slug).read_text())
    age = datetime.now(timezone.utc) - datetime.fromisoformat(news["made"])
    if age > FRESH:
        print(f"[writer] the brief is {age} old: run the 'Comments for the writer' workflow and pull main first")
        return 2

    def answer(system: str, user: str, schema: dict | None) -> str:
        key = hashlib.sha256(json.dumps([system, user, schema]).encode()).hexdigest()[:10]
        ask, reply = desk / f"{key}.ask.md", desk / f"{key}.answer.json"
        if reply.exists():
            return reply.read_text()
        shape = f"\n\n# Answer as JSON in this shape\n\n{json.dumps(schema)}" if schema else ""
        ask.write_text(f"# Instructions\n\n{system}\n\n# Request\n\n{user}{shape}\n")
        raise Unanswered(f"read {ask}\n[writer] save the JSON answer as {reply}, then run this again")

    llm.ANSWER = answer
    engage.comments = lambda niche, video, limit=50: news["comments"].get(video["id"], [])
    direct.subscribers = lambda niche: news["subscribers"]
    try:
        ep, ideas = island.write_episode(niche)
        replies = engage.draft_all(niche, state.load(slug)["videos"])
    except Unanswered as todo:
        print(f"[writer] {todo}")
        return 3
    finally:
        llm.ANSWER = None
    script = {**ep.model_dump(), "_demo_comments": ideas, "_replies": replies, "_niche": slug}
    (desk / "script.json").write_text(json.dumps(script, indent=1))
    packed = pack(script)
    (desk / "script.b64").write_text(packed)
    print(f"[writer] done: {ep.topic}, {len(ep.scenes)} beats, {sum(len(b.narration.split()) for b in ep.scenes)} words, "
          f"{len(replies)} replies, {len(packed)} characters packed\n{desk / 'script.json'}\n{desk / 'script.b64'}")
    if len(packed) > INPUT_LIMIT:
        print("[writer] too big to hand over: use fewer or simpler custom builds")
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))
