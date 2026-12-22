"""The 3D 'comments decide' island: a persistent world that grows every episode.

The LLM writes short beats (one camera shot each, ~2-3 seconds) plus world changes.
This module keeps the world between episodes, turns an episode into a render spec for
render3d/ (three.js in headless Chrome) and composites the game HUD on top."""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re
import subprocess
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from . import designer, engage, hud, llm, state
from .assemble import MIN_SECONDS, _pick_music, scene_spans
from .config import ROOT, Niche
from .voice import Word, duration

RENDER3D = ROOT / "render3d"
FPS = 24  # the software renderer draws every frame, so this sets the GitHub minutes used

# footprint radius of each buildable prop, mirrors CATALOG in render3d/props.js
FOOTPRINT = {
    "house": 1.0, "farm": 1.5, "windmill": 0.9, "tower": 0.8, "market": 0.9, "well": 0.7, "lighthouse": 0.7,
    "statue": 0.7, "castle": 1.7, "rocket": 1.2, "tent": 0.8, "campfire": 0.5, "crate": 0.4, "fountain": 1.0,
    "dock": 0.6, "blimp": 2.0, "sign": 0.4, "wall": 0.9, "mine": 1.1, "treehouse": 0.9,
}
Buildable = Literal["none", "house", "farm", "windmill", "tower", "market", "well", "lighthouse", "statue", "castle",
                    "rocket", "tent", "campfire", "crate", "fountain", "dock", "blimp", "sign", "wall", "mine", "treehouse", "custom"]
Shot = Literal["flyin", "establish", "topdown", "closeup", "push", "pip", "crowd", "under", "rival", "pan", "sky"]
Event = Literal["none", "build", "remove", "coins", "fireworks", "crumble", "storm", "crow_flyby", "visitor", "cheer"]
KINGDOM_GOAL = 25  # buildings for a full progress bar


class Beat(BaseModel):
    narration: str = Field(description="5 to 12 spoken words. One beat = one camera shot of about 2-3 seconds")
    shot: Shot = Field(description="Camera: flyin (swoop in, good for the opening), establish (wide orbit), topdown, "
                       "closeup/push (on target), pip (on Pip the chick), crowd (villagers), under (below the island), "
                       "rival (the crow island), pan (slide past target), sky (look up)")
    target: str = Field(default="", description="A building id from the world list, 'pip', or empty for the island centre")
    event: Event = Field(default="none", description="What happens on screen at the start of this beat")
    build: Buildable = Field(default="none", description="When event is build: what gets built. 'custom' for anything not in the list")
    custom_name: str = Field(default="", description="When build is custom: its name, max 3 words, like 'asparagus house'")
    custom_look: str = Field(default="", description="When build is custom: one sentence on what it looks like, for the 3D artist: "
                             "main shape, colors and the one detail that makes it funny")
    remove_id: str = Field(default="", description="When event is remove: the building id that is destroyed")
    coins_change: int = Field(default=0, description="Coins gained (+) or spent/lost (-) in this beat")
    villagers_change: int = Field(default=0, description="Villagers who arrive (+) or leave (-) in this beat")
    pop: str = Field(default="", description="Optional pop-up badge, max 3 words, like 'KA-CHING!' or '+1 PART' or 'OH NO'")


class WorldEpisode(BaseModel):
    scenes: list[Beat]
    title: str = Field(description="Post title, max 80 characters: the strangest thing that happens, for someone who has never seen "
                       "the channel, e.g. 'The crows stole our campfire (you decide what's next)'. No day or episode number")
    description: str = Field(description="Caption: one line, then 'Comment A or B, or your own idea', then 'Follow to build the island with us'")
    hashtags: list[str]
    pinned_comment: str = Field(description="Restates the choice: 'A: ... or B: ...? Most liked answer decides tomorrow'")
    choice_a: str = Field(description="Option A, max 4 words")
    choice_b: str = Field(description="Option B, max 4 words")
    time_of_day: Literal["day", "sunset", "night", "storm"] = "day"
    summary: str = Field(description="Two sentences: what happened this episode, for continuity")
    featured_comment: int = Field(default=-1, description="Index of the top comment this episode is built around, or -1")
    sources: list[str] = Field(default_factory=list)
    fact_check_notes: str = ""
    topic: str = ""
    counter: str = ""


class DesignedEpisode(WorldEpisode):
    """An episode plus the 3D designs for its custom builds, one per custom build beat, in order."""
    designs: list[designer.Blueprint] = Field(default_factory=list)


def _repair(ep: WorldEpisode) -> None:
    """A beat that names a custom build but forgot to set the event still builds it."""
    for b in ep.scenes:
        if b.custom_name and b.build in ("none", "custom") and b.event in ("none", "build"):
            b.event, b.build = "build", "custom"


def _is_custom(b: Beat) -> bool:
    return b.event == "build" and b.build == "custom"


SYSTEM = """You write "{channel}", a serialized "comments decide" island-builder story for vertical video (YouTube Shorts, Reels).
It is rendered as a 3D game world, one camera shot per beat, so you are also the director.

Series bible:
{bible}

Rules:
- 26 to 30 beats, 190 to 210 spoken words in total (about 65 seconds at a fast pace). Never under 190 or over 215 words.
- Every beat is 5 to 12 words: fast cuts like a game recap. Vary the shot every beat; never the same shot twice in a row.
- Beat 1: the strangest or most dangerous thing in this episode, already happening on screen, clear to someone who has never seen
  the channel. Use shot "flyin". No greeting, no day number, no recap.
- Beat 2: the vote result ("You chose B!" plus the real split if given; never invent numbers) with a pop like "YOU VOTED B".
- If top comments are given, bring up to 3 of their ideas to life, literally. Say the viewer's name
  for each one, and set featured_comment to the index of the biggest. Skip rude names and ideas. Never invent a viewer or a comment.
- Something must happen on screen every few seconds: at least 7 beats with an event, at least 2 of them "build"
  (Day 1 too: e.g. build a campfire and a tent with the starting coins) and at least 2 coin changes.
  Use "establish" at most 4 times. Prefer closeup/push/pan on the building that is being talked about.
- Make the choice happen on screen with events: build what was chosen (closeup/push on it), coins flying when money comes in,
  crumble or storm when things go wrong, crow_flyby when the rivals show up, fireworks for a big win,
  visitor when a trader or stranger arrives (a blimp floats past). Only describe things the viewer can really see: the buildings,
  Pip, villagers, crows, coins, rain, the waterfall, the clouds, the crow island.
- Coins: change them with coins_change and keep them honest (never below 0). Buildings cost about 20 to 80 coins.
- Mention once per episode: "every new follower becomes a villager on the island".
- End on a twist, then a real dilemma: second-to-last beat sets it up, last beat says "Comment A to <option A>, B to <option B>, or your own idea."
  Use shot "establish" for the last two beats. Both options must be tempting and buildable, and at least one should be absurd.
- You can build ANYTHING: set build to "custom" and describe it with custom_name and custom_look. Every episode has 1 to 3 custom builds,
  at least one of them absurd (an asparagus house, a toilet with a chimney, a volcano that shoots pizza). When a viewer asks for
  something, build exactly that. Use the build list for ordinary things. Each custom build must be one solid object, not a person or animal
  that walks around; a giant statue of one is fine. The beat after a custom build shows it again or reacts to it.
- Only target or remove building ids that exist (or were built earlier in this episode;
  new buildings get ids in order: {next_ids}).
- Speak to the viewer as "you". No gore, no real people, no real brands, nothing scary for kids beyond cartoon peril.
"""


# ---------------- persistent world ----------------

def _world(niche: Niche) -> dict:
    ser = state.load(niche.slug).get("series") or {}
    w = ser.get("world")
    if not w:
        start = niche.series.get("start", {})
        w = {"size": start.get("size", 0.35), "coins": start.get("coins", 100), "day": 0,
             "villagers": start.get("villagers", 6), "buildings": [], "next_id": 1}
    if "water" not in w:
        w["water"] = _water_angle(w["buildings"])
    return w


WATER_FROM, POND_AT = 3.9, 4.5  # the pond and stream start here and run to the edge, see buildWater in render3d/world.js


def _in_water(angle: float | None, x: float, z: float, r: float) -> bool:
    """Would something of radius r at x, z touch the pond (radius 1.5) or the stream (half width 0.7)?"""
    if angle is None:
        return False
    c, s = math.cos(angle), math.sin(angle)
    along, side = x * c + z * s, abs(z * c - x * s)
    return math.hypot(along - POND_AT, side) < 1.6 + r or (along > WATER_FROM and side < 0.8 + r)


def _water_angle(buildings: list[dict]) -> float | None:
    """Direction of the waterfall: the free side farthest from existing buildings, or None if the island is full."""
    free = [a for a in (math.tau * k / 48 for k in range(48)) if not any(_in_water(a, b["x"], b["z"], _footprint(b)) for b in buildings)]
    if not free:
        return None
    gap = lambda a: min((abs(math.remainder(a - math.atan2(b["z"], b["x"]), math.tau)) for b in buildings), default=0)
    # with no buildings yet, put it across from the sunny side the camera likes
    return round(max(free, key=gap) if buildings else 3.1, 3)


def _footprint(b: dict) -> float:
    if b.get("blueprint"):
        return designer.SIZES[b["blueprint"]["size"]]
    return FOOTPRINT.get(b["type"], 0.8)


def _spot(w: dict, r: float, bid: str) -> tuple[float, float]:
    """A free spot on the island for a new building. Stable: stored with the building forever."""
    rnd = random.Random(int(hashlib.md5(bid.encode()).hexdigest()[:8], 16))
    for _ in range(6):
        R = 6 + 5 * w["size"]
        taken = [(b["x"], b["z"], _footprint(b)) for b in w["buildings"]] + [(0.0, 0.0, 2.3)]
        for _ in range(400):
            a, d = rnd.random() * math.tau, 2.8 + rnd.random() * max(0.1, R - r - 3.4)
            x, z = math.cos(a) * d, math.sin(a) * d
            if not _in_water(w.get("water"), x, z, r) and all(math.hypot(x - ox, z - oz) > orr + r + 0.6 for ox, oz, orr in taken):
                return round(x, 2), round(z, 2)
        w["size"] = round(w["size"] + 0.12, 2)  # no room: the island grows
    return 0.0, 0.0


def _apply(w: dict, ep: WorldEpisode) -> tuple[dict, list[dict]]:
    """Plays the episode's beats on a copy of the world. Returns the new world and per-beat stats."""
    w = json.loads(json.dumps(w))
    w["day"] += 1
    per_beat = []
    designs = iter(getattr(ep, "designs", []))
    for b in ep.scenes:
        b.coins_change = max(-w["coins"], b.coins_change)
        w["coins"] += b.coins_change
        w["villagers"] = max(0, w["villagers"] + b.villagers_change)
        if b.event == "build" and b.build != "none":
            bid = f"b{w['next_id']}"
            w["next_id"] += 1
            new = {"id": bid, "type": b.build}
            if _is_custom(b):
                bp = next(designs)
                new |= {"name": bp.name, "blueprint": bp.model_dump(exclude={"name"}, exclude_defaults=True)}
            x, z = _spot(w, _footprint(new), bid)
            rot = round(math.atan2(-x, -z) + math.pi, 3)  # face the island centre
            w["buildings"].append({**new, "x": x, "z": z, "rot": rot})
            w["size"] = round(min(3.0, w["size"] + 0.03), 3)
            b.target = bid
        elif b.event == "remove" and b.remove_id:
            w["buildings"] = [x for x in w["buildings"] if x["id"] != b.remove_id]
        per_beat.append({"coins": w["coins"], "villagers": w["villagers"], "buildings": len(w["buildings"])})
    return w, per_beat


# ---------------- writing ----------------

def write_episode(niche: Niche) -> tuple[DesignedEpisode, list[dict]]:
    st = state.load(niche.slug)
    ser = st.get("series") or {"episode": 0, "story": [], "choice": None}
    w = _world(niche)
    number = ser.get("episode", 0) + 1

    vote_note, coms = "This is day 1. Open with a hook that sets up the premise in one line.", []
    if ser.get("choice"):
        from .series import _tally
        last = next((v for v in reversed(st["videos"]) if v.get("status") in ("scheduled", "posted")), None)
        coms = engage.comments(niche, last) if last else []
        a, b = _tally(coms)
        ca, cb = ser["choice"]
        if a + b > 0:
            winner = "A" if a >= b else "B"
            vote_note = f"Yesterday's choice was A: {ca} or B: {cb}. The comments picked {winner} ({round(100 * max(a, b) / (a + b))}% of votes)."
        else:
            winner = "A" if number % 2 else "B"
            vote_note = f"Yesterday's choice was A: {ca} or B: {cb}. Nobody voted, so Pip picked {winner}. Say Pip picked it, not the viewers."
        coms = [c for c in coms if len(c["text"]) > 12][:8]
        if coms:
            vote_note += "\nTop comments (index: viewer name: text):\n" + "\n".join(f"{i}: {c.get('user') or 'a viewer'}: {c['text'][:200]}" for i, c in enumerate(coms))

    listing = "\n".join(f"- {b['id']}: {b.get('name') or b['type']}" for b in w["buildings"]) or "- none yet (just palm trees, rocks and Pip)"
    nid = w["next_id"]
    story = "\n".join(f"Day {i+1}: {s}" for i, s in enumerate(ser.get("story", [])[-12:])) or "(nothing yet)"
    ep = llm.structured(
        SYSTEM.format(channel=niche.name, bible=niche.series.get("bible", niche.description), next_ids=", ".join(f"b{nid + k}" for k in range(4))),
        f"Today is {date.today().isoformat()}. Write day {w['day'] + 1}.\n\nStory so far:\n{story}\n\n"
        f"World now: {w['coins']} coins, {w['villagers']} villagers.\nBuildings:\n{listing}\n\n"
        f"Build list: {', '.join(FOOTPRINT)}\n\n{vote_note}",
        WorldEpisode,
    )
    _repair(ep)
    action = sum(b.event != "none" for b in ep.scenes)
    builds = sum(b.event == "build" and b.build != "none" for b in ep.scenes)
    custom = sum(_is_custom(b) for b in ep.scenes)
    if action < 6 or builds < 1 or custom < 1:  # too static or too ordinary: ask once more
        print(f"[island] only {action} events / {builds} builds / {custom} custom, rewriting")
        ep = llm.structured(
            SYSTEM.format(channel=niche.name, bible=niche.series.get("bible", niche.description), next_ids=", ".join(f"b{nid + k}" for k in range(4))),
            f"Today is {date.today().isoformat()}. Write day {w['day'] + 1}.\n\nStory so far:\n{story}\n\n"
            f"World now: {w['coins']} coins, {w['villagers']} villagers.\nBuildings:\n{listing}\n\n"
            f"Build list: {', '.join(FOOTPRINT)}\n\n{vote_note}\n\nYour last draft was too static or too ordinary: "
            f"add more on-screen events (builds, coins, crows, storm) and an absurd custom build, as the rules require.",
            WorldEpisode,
        )
    _repair(ep)
    ep = DesignedEpisode(**ep.model_dump())
    ep.designs = designer.design([(b.custom_name or "strange thing", b.custom_look or b.narration) for b in ep.scenes if _is_custom(b)])
    ep.topic = f"Day {w['day'] + 1}"
    ep.hashtags = list(dict.fromkeys(ep.hashtags + niche.hashtags))[:8]
    return ep, coms


def commit(niche: Niche, ep: WorldEpisode, new_world: dict) -> None:
    st = state.load(niche.slug)
    ser = st.setdefault("series", {"episode": 0, "story": [], "choice": None})
    ser["episode"] = ser.get("episode", 0) + 1
    ser.setdefault("story", []).append(ep.summary)
    ser["choice"] = [ep.choice_a, ep.choice_b]
    ser["world"] = new_world
    ser["counter"] = f"DAY {new_world['day']} | {new_world['coins']} COINS"
    state.save(niche.slug, st)


# ---------------- rendering ----------------

ALT_SHOTS = ["pan", "crowd", "establish", "topdown", "pip", "closeup"]


def build_spec(niche: Niche, world: dict, ep: WorldEpisode, spans, followers: int) -> dict:
    """Render spec: the world as it was, plus this episode's events and one shot per beat
    (long beats are split so a cut lands every ~2.5 seconds)."""
    ids = {b["id"] for b in world["buildings"]}
    events, shots = [], []
    for i, (b, (a, z)) in enumerate(zip(ep.scenes, spans)):
        t = a + 0.25
        target = b.target if (b.target in ids or b.target == "pip") else ("pip" if b.shot == "pip" else "")
        shot = b.shot
        if b.event == "build" and b.build != "none" and b.target:
            nb = next((x for x in world["_after"]["buildings"] if x["id"] == b.target), None)
            if nb:
                events.append({"t": t, "type": "build", "building": nb})
                ids.add(nb["id"])
                target = nb["id"]
                shot = shot if shot in ("closeup", "push", "pan") else "push"
        elif b.event == "remove" and b.remove_id in ids:
            events.append({"t": t + 0.6, "type": "remove", "id": b.remove_id})
            target, shot = b.remove_id, shot if shot in ("closeup", "push", "pan", "establish") else "closeup"
        elif b.event == "coins" or b.coins_change > 0:
            events.append({"t": t, "type": "coins"})
        elif b.event == "storm":
            events.append({"t": t, "type": "storm", "dur": max(3.0, z - a + 2)})
        elif b.event in ("fireworks", "crumble", "crow_flyby", "visitor", "cheer"):
            events.append({"t": t, "type": b.event})
        if (shot in ("closeup", "push", "pan") and not target):
            shot = "establish"
        if z - a > 3.4:  # split long beats for pace
            mid = a + (z - a) / 2
            pool = ALT_SHOTS if target else [s for s in ALT_SHOTS if s not in ("closeup", "pan")]
            alt = next(s for s in pool[i % len(pool):] + pool if s != shot)
            shots += [{"start": a, "end": mid, "camera": shot, "target": target},
                      {"start": mid, "end": z, "camera": alt, "target": target if alt in ("closeup", "pan") else ("pip" if alt == "pip" else "")}]
        else:
            shots.append({"start": a, "end": z, "camera": shot, "target": target})
    total = spans[-1][1]
    seed = int(hashlib.md5(niche.slug.encode()).hexdigest()[:6], 16)  # same decor every episode
    return {
        "seed": seed, "duration": total, "scale": float(os.environ.get("RENDER_SCALE", "0.75")),
        "world": {"size": world["size"], "people": min(400, world["villagers"] + followers),
                  "time_of_day": ep.time_of_day, "water": world.get("water"), "buildings": world["buildings"]},
        "shots": shots, "events": events,
    }


def render(spec: dict, workdir: Path) -> Path:
    spec_path, out = workdir / "world.json", workdir / "world.mp4"
    spec_path.write_text(json.dumps(spec))
    subprocess.run(["node", str(RENDER3D / "render.mjs"), str(spec_path), str(out), "--fps", str(FPS)],
                   check=True, cwd=RENDER3D, env=os.environ.copy())
    return out


def _fmt(n: int) -> str:
    return f"{n:,}"


def compose(niche: Niche, ep: WorldEpisode, world_before: dict, per_beat: list[dict], spans, words: list[Word],
            followers: int, voice_mp3: Path, world_mp4: Path, workdir: Path, featured: dict | None) -> Path:
    total = spans[-1][1]
    day = world_before["day"] + 1
    # one stats-bar image per distinct state, switched in at the beat where it changes
    bars, last = [], None
    for (a, _), s in zip(spans, per_beat):
        key = (s["coins"], s["villagers"], s["buildings"])
        if key != last:
            png = workdir / f"hud_{len(bars)}.png"
            hud.stats_bar([("Day", str(day)), ("Coins", _fmt(s["coins"])), ("Villagers", _fmt(s["villagers"] + followers)),
                           ("Buildings", str(s["buildings"]))],
                          ("Kingdom", 100 * s["buildings"] / KINGDOM_GOAL), niche.accent_color, png)
            bars.append([png, a, total])
            if len(bars) > 1:
                bars[-2][2] = a
            last = key

    pops = []
    for b, (a, _) in zip(ep.scenes, spans):
        text = b.pop or (f"+{b.coins_change} COINS" if b.coins_change > 0 else f"{b.coins_change} COINS" if b.coins_change < 0
                         else f"+1 {(b.custom_name if _is_custom(b) and b.custom_name else b.build).upper()}" if b.event == "build" and b.build != "none" else "")
        if text:
            pops.append((a + 0.15, text))
    choice_start = max(0.0, total - 5.5)
    ass_lines = hud.word_events(words) + hud.pop_events(pops)
    ass = workdir / "hud.ass"
    ass.write_text("\n".join([
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "WrapStyle: 2", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        *hud.ASS_STYLES, "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        *ass_lines,
    ]) + "\n")

    inputs = ["-i", str(world_mp4), "-i", str(voice_mp3)]
    music = _pick_music()
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
    graph, cur, idx = ["[0:v]scale=1080:1920:flags=lanczos,setsar=1[base]"], "[base]", 3 if music else 2
    for k, (png, a, z) in enumerate(bars):
        inputs += ["-i", str(png)]
        graph.append(f"{cur}[{idx}:v]overlay=0:0:enable='between(t,{a:.2f},{z:.2f})'[s{k}]")
        cur, idx = f"[s{k}]", idx + 1
    if featured:
        png = workdir / "comment.png"
        hud.comment_card(featured.get("platform", "youtube"), featured.get("user") or "viewer", featured["text"], featured.get("likes", 0), png)
        a = spans[0][1] if len(spans) > 1 else 0.6
        inputs += ["-i", str(png)]
        graph.append(f"{cur}[{idx}:v]overlay=0:0:enable='between(t,{a:.2f},{a + 3.2:.2f})'[cc]")
        cur, idx = "[cc]", idx + 1
    for letter, text, color, y, delay in (("A", ep.choice_a, "#FF7A2F", 900, 0.0), ("B", ep.choice_b, "#2F86FF", 1090, 0.35)):
        png = workdir / f"choice_{letter}.png"
        hud.choice_card(letter, text, color, y, png)
        inputs += ["-loop", "1", "-t", f"{total:.2f}", "-i", str(png)]
        t0 = choice_start + delay  # slides in from the side
        graph.append(f"{cur}[{idx}:v]overlay=x='-1080*pow(1-min(1,max(0,(t-{t0:.2f})/0.3)),3)':y=0:enable='gte(t,{t0:.2f})'[ch{letter}]")
        cur, idx = f"[ch{letter}]", idx + 1
    graph.append(f"{cur}ass={ass.name}:fontsdir={ROOT / 'assets' / 'fonts'}[vid]")
    if music:
        graph.append(f"[1:a]apad=whole_dur={total:.3f}[v];[2:a]volume=0.10[m];[v][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
    else:
        graph.append(f"[1:a]apad=whole_dur={total:.3f}[a]")

    final = workdir / "final.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(graph),
        "-map", "[vid]", "-map", "[a]", "-t", f"{total:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", str(FPS), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(final),
    ], check=True, cwd=workdir)
    return final


def produce(niche: Niche, ep: WorldEpisode, words: list[Word], voice_mp3: Path, workdir: Path,
            comments: list[dict] | None = None, followers: int | None = None) -> tuple[Path, dict]:
    """Renders one episode. Returns the final video and the world after it (commit it once rendered)."""
    if followers is None:
        try:
            from . import direct
            followers = direct.follower_count(niche) or 0
        except Exception:
            followers = 0
    before = _world(niche)
    after, per_beat = _apply(before, ep)
    before["_after"] = after
    before["size"] = after["size"]  # the island's size for this episode (new spots need the room)
    total = max(duration(voice_mp3) + 0.6, MIN_SECONDS)
    spans = scene_spans(ep.scenes, words, total)
    spec = build_spec(niche, before, ep, spans, followers)
    print(f"[island] rendering {len(spec['shots'])} shots, {len(spec['events'])} events, {total:.1f}s")
    world_mp4 = render(spec, workdir)
    featured = None
    if comments and 0 <= ep.featured_comment < len(comments):
        featured = comments[ep.featured_comment]
    final = compose(niche, ep, before, per_beat, spans, words, followers, voice_mp3, world_mp4, workdir, featured)
    ep.counter = f"DAY {after['day']} | {after['coins']} COINS"
    return final, after
