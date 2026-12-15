"""Picks a topic and writes the video script with Claude."""
from __future__ import annotations

import json
from datetime import date
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

from .config import Niche
from .topics import Candidate

MODEL = "claude-opus-5-5"


class Scene(BaseModel):
    narration: str = Field(description="The words spoken in this scene, verbatim. Scenes joined in order form the full voiceover.")
    visual: Literal["ai_clip", "stock", "card"] = Field(
        description="ai_clip: a generated cinematic clip (use for the hook only). stock: real stock footage. card: animated text/diagram card for facts, numbers, steps, comparisons."
    )
    visual_prompt: str = Field(description="ai_clip: a vivid one-shot video prompt, vertical framing, no text, no real people. stock: a 2-4 word stock footage search query. card: leave empty.")
    on_screen_text: str = Field(description="Short headline shown on screen, max 6 words. Empty for none.")


class VideoScript(BaseModel):
    topic: str = Field(description="The topic chosen, in a few words")
    angle: str = Field(description="Why this is interesting right now, one sentence")
    scenes: list[Scene]
    title: str = Field(description="Video title, max 80 characters, curiosity-driven, no clickbait lies")
    description: str = Field(description="Post caption: 1-2 lines plus a question to drive comments")
    hashtags: list[str]
    pinned_comment: str = Field(description="A discussion question to pin as the first comment")
    sources: list[str] = Field(description="URLs or publications the facts come from")
    fact_check_notes: str = Field(description="Any claim you are less than sure of; empty if none")


SYSTEM = """You write short-form vertical videos (TikTok, YouTube Shorts, Reels) for a faceless channel.

Rules for every script:
- 150 to 190 spoken words total, which runs about {seconds} seconds. TikTok only pays for videos over 60 seconds, so never go under 150 words.
- Scene 1 is the hook: one punchy line under 12 words that creates a curiosity gap or bold claim the video pays off. It uses visual "ai_clip".
- 6 to 10 scenes. After the hook, prefer "card" for numbers, steps, lists and comparisons and "stock" for everything else. Only scene 1 is "ai_clip".
- Plain, energetic, conversational English. Short sentences. No filler like "In today's video".
- Every fact must be accurate and current. Never invent statistics, quotes, prices or release dates. If unsure, leave it out and note it in fact_check_notes.
- End with a direct question to the viewer that is easy to answer in a comment (pick A or B, name a tool, guess a number).
- Each video must feel distinct: vary the hook style (question, bold claim, "stop doing X", surprising number, mini-story).
- Never impersonate or depict real people, never give personalized financial, legal or medical advice, and never use fear or distress as bait.
"""


def write_script(niche: Niche, candidates: list[Candidate], recent_titles: list[str]) -> VideoScript:
    client = anthropic.Anthropic()
    listing = "\n".join(
        f"{i+1}. {c.title} ({c.url}) {c.summary[:200]}" for i, c in enumerate(candidates)
    ) or "(no fresh news today: choose an evergreen topic that fits the niche)"
    recent = "\n".join(f"- {t}" for t in recent_titles[-60:]) or "- none yet"
    user = f"""Today is {date.today().isoformat()}.

Channel: {niche.name}
Niche: {niche.description}
Audience: {niche.audience}
Tone: {niche.tone}
Topics to stay away from: {", ".join(niche.banned_topics) or "none"}

Fresh topic candidates:
{listing}

Topics already covered (do not repeat or closely re-angle these):
{recent}

Pick the single candidate (or a better evergreen topic in the niche) most likely to get high watch-time and comments with this audience, then write the full video."""

    response = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        thinking={"type": "adaptive"},
        output_config={"effort": "high"},
        system=SYSTEM.format(seconds=niche.target_seconds),
        messages=[{"role": "user", "content": user}],
        output_format=VideoScript,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"Script generation stopped: {response.stop_reason}")
    script = response.parsed_output
    script.hashtags = list(dict.fromkeys(script.hashtags + niche.hashtags))[:8]
    return script


def full_narration(script: VideoScript) -> str:
    return " ".join(s.narration.strip() for s in script.scenes)


def save(script: VideoScript, path) -> None:
    path.write_text(json.dumps(script.model_dump(), indent=2))


def load(path) -> VideoScript:
    return VideoScript.model_validate_json(path.read_text())
