"""The show's own running plot: a threat that builds over several episodes and strikes on a set day.

The show decides what is coming. Viewers decide how the island gets ready, and that decides how it ends."""
from __future__ import annotations

from pydantic import BaseModel, Field

from . import llm

ATTACK_STEP = 7          # episodes until the attack: about three real days at two a day, so viewers have time to add things
LAST_STEP = ATTACK_STEP + 1
FIRST_THREAT = "This first plot is the crow invasion: the crows of the gloomy neighbour island are coming for ours. Work out why and how."
_BUILD_UP = ("GETTING READY. Today belongs to the viewers: what they chose and suggested goes up, and we see what it could do in the battle. "
             "The threat only shows itself once, in today's sign. {hint} The final choice is what to add next to the defence.")
_HINTS = ("Show one new hint about the weakness, clearer than the last, without explaining it.", "Test one thing the viewers built: it works, or shows a funny flaw.")
STEPS = {
    1: "THE FIRST SIGN. Something is wrong, and by the end we know what is coming and that it strikes in {left} days. "
       "The final choice is the first step of the defence.",
    2: "THE CLUE. The threat gets closer and does a little damage. Pip discovers a hint about its weakness. Show the hint, "
       "don't explain it: viewers should work it out in the comments. The final choice is about how to defend, and one option fits the weakness better.",
    **{k: _BUILD_UP.replace("{hint}", _HINTS[k % 2]) for k in range(3, ATTACK_STEP - 1)},
    ATTACK_STEP - 1: "THE LAST DAY. It is nearly here. Test the defences the viewers built and show one gap. The final choice closes the gap: "
       "one option fits the weakness, the other is tempting but risky.",
    ATTACK_STEP: "THE ATTACK. It strikes from the first beat; use the attack event at least twice. The defences viewers chose work or fail on screen, "
       "honestly, by how well they fit the weakness. Stop at the most desperate moment. The final choice is the last move that decides the battle.",
    LAST_STEP: "THE OUTCOME. Play the viewers' last move first. If their defences and last move fit the weakness, the island wins: use the shield event, "
       "fireworks and the reward. If not, they lose something real (remove a building, lose coins), but the island survives. "
       "Then calm, and one small strange hint that something new is out there. The final choice is what to do with the peace.",
}


class Plot(BaseModel):
    title: str = Field(description="What viewers call it, max 3 words, like 'Crow invasion'")
    threat: str = Field(description="Who or what is coming and what it wants, two sentences")
    signs: list[str] = Field(description=f"{ATTACK_STEP - 1} signs, each a bit scarier than the last, one per episode before the attack")
    weakness: str = Field(description="One specific, fair, funny weakness that a viewer can work out and build a defence for")
    stakes: str = Field(description="What the island loses if the defence fails")
    reward: str = Field(description="What the island wins if it holds")


SYSTEM = """You plan the running plot of "{channel}", a family-friendly cartoon series about a floating island.
{bible}

Plan one threat that builds for {build_up} short episodes, attacks in the next one and is settled in the one after. The show decides the threat;
viewers decide in the comments how to defend. So it must be easy to understand in one sentence, have a clear deadline, and have a weakness
that can be worked out from clues and answered by building something.
The renderer can show: crows flying past or attacking, storms, the island's edge crumbling, a stranger's blimp, coins, the gloomy crow island,
buildings appearing or being destroyed, and any single object you can name. It can't show new walking or flying creatures, so the attackers
are the crows, the weather, the sky itself or the stranger, helped by strange objects. Grow it out of the story so far. Don't repeat an earlier plot.
Cartoon peril only."""


def current(ser: dict, channel: str, bible: str, story: str, buildings: str) -> dict:
    """The plot for the next episode, one step on from the last one, or a new plot when the last one is over."""
    p = ser.get("plot")
    if p and p["step"] < LAST_STEP:
        return {**p, "step": p["step"] + 1}
    past = ser.get("past_plots", [])
    new = llm.structured(SYSTEM.format(channel=channel, bible=bible, build_up=ATTACK_STEP - 1),
                         f"Story so far:\n{story}\n\nOn the island:\n{buildings}\n\nEarlier plots: {', '.join(past) or 'none'}"
                         + ("" if past else f"\n\n{FIRST_THREAT}"), Plot)
    return {**new.model_dump(), "step": 1, "defences": []}


def brief(p: dict) -> str:
    left = ATTACK_STEP - p["step"]
    lines = [f"THE PLOT (yours to run): {p['title']}. {p['threat']}", f"At stake: {p['stakes']} Reward for winning: {p['reward']}",
             f"Secret weakness (never say it outright before the attack): {p['weakness']}",
             f"Built by viewers since it began: {', '.join(p['defences']) or 'nothing yet'}"]
    if left > 0:
        lines.append(f"Today's sign: {p['signs'][min(p['step'], len(p['signs'])) - 1] if p['signs'] else p['threat']}")
        lines.append(f"Say out loud that it strikes in {left} day{'s' if left > 1 else ''}, no other number.")
    return "\n".join(lines + [f"This episode is part {p['step']} of {LAST_STEP}. " + STEPS[p["step"]].format(left=left)])


def countdown(p: dict | None) -> tuple[str, float] | None:
    """Label and fill of the on-screen danger bar."""
    if not p or p["step"] > ATTACK_STEP:
        return None
    left = ATTACK_STEP - p["step"]
    return (f"{p['title']} in {left} day{'s' if left > 1 else ''}" if left else f"{p['title']} is here!"), 100 * p["step"] / ATTACK_STEP
