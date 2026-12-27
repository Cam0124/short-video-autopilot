"""Designs one-off island objects (an asparagus house, a toilet castle...) out of simple 3D shapes.

The LLM returns a Blueprint; render3d/props.js turns it into a model. Values are clamped here
so a sloppy answer still renders, and the renderer scales every model to its size class."""
from __future__ import annotations

from typing import Literal

from PIL import ImageColor
from pydantic import BaseModel, Field, field_validator

from . import llm

MIN_PARTS, MAX_PARTS = 6, 60
# footprint radius per size class, mirrors CUSTOM_SIZES in render3d/props.js
SIZES = {"small": 0.9, "medium": 1.3, "large": 1.9}


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


class Part(BaseModel):
    shape: Literal["box", "sphere", "cylinder", "cone", "pyramid", "torus", "ring", "capsule", "dome"]
    color: str = Field(description="Hex color like #69c04a")
    x: float = Field(description="Centre of the part, left (-) to right (+)")
    y: float = Field(description="Centre of the part, height above the ground")
    z: float = Field(description="Centre of the part, back (-) to front (+)")
    w: float = Field(description="Width along x")
    h: float = Field(description="Height along y")
    d: float = Field(description="Depth along z")
    rx: float = Field(default=0, description="Tilt around x in degrees")
    ry: float = Field(default=0, description="Turn around y in degrees")
    rz: float = Field(default=0, description="Tilt around z in degrees")
    finish: Literal["matte", "shiny", "glow", "glass", "wood", "brick", "stone", "tiles", "cloth", "fur"] = "matte"
    pattern: Literal["none", "stripes", "swirl", "dots", "checks"] = Field(default="none", description="A second colour on a matte, cloth or wood part")
    color2: str = Field(default="#ffffff", description="Hex color of the pattern")
    motion: Literal["none", "spin", "sway", "bob"] = "none"

    @field_validator("color", "color2")
    @classmethod
    def _color(cls, v: str) -> str:
        # models also answer "red", "#fc0" or "rgb(255, 204, 0)"
        try:
            return "#{:02x}{:02x}{:02x}".format(*ImageColor.getrgb(v.strip().lower().replace("grey", "gray"))[:3])
        except ValueError:
            return "#cccccc"

    @field_validator("x", "y", "z")
    @classmethod
    def _pos(cls, v: float) -> float:
        return _clamp(v, -12, 12)

    @field_validator("w", "h", "d")
    @classmethod
    def _size(cls, v: float) -> float:
        return _clamp(abs(v), 0.03, 12)


class Blueprint(BaseModel):
    name: str = Field(description="Same name as in the request, max 3 words")
    size: Literal["small", "medium", "large"] = Field(description="small = a prop, medium = a house, large = a landmark")
    parts: list[Part]


class Blueprints(BaseModel):
    designs: list[Blueprint]


SYSTEM = """You are a 3D toy designer. You build funny, instantly recognizable low-poly models out of simple shapes for a cozy
cartoon island seen on a phone screen.

Coordinates: 1 unit is about 1 metre, y is up, the ground is y=0 and the front faces +z. x, y, z is the CENTRE of each part, so a box
of height 2 standing on the ground has y=1. w, h, d are full sizes along x, y, z before rotation.
Shapes: box; sphere (an ellipsoid if w, h, d differ); cylinder and capsule (upright along y); cone (point up); pyramid (4 sides, point up);
dome (top half of a sphere, flat side down); torus (a donut standing up and facing the front, d is its thickness); ring (a donut lying flat, h is its thickness).

Rules:
- 12 to 40 parts for each design. Every part touches another part or the ground; nothing floats unless the idea needs it.
- Get the silhouette right first with a few big parts, and exaggerate the feature that makes the object recognizable.
- Then add detail on the front (+z): a door, windows, eyes, a sign shape, trim. Put details slightly proud of the surface behind
  them, never hidden inside it.
- If it is a building, give it a clear door and windows so it reads as a building AND as the silly object.
- Bright, saturated, contrasting colors. Neighbouring parts should differ in color. The island grass is #69c04a, so avoid
  that exact green next to the ground.
- finish is what a part is made of, and it shows up close, so choose it for each part: wood (planks), brick, stone (masonry), tiles (round roof tiles), cloth, fur (animals,
  hair, plush toys; at most 6 parts), shiny for metal, glass for windows and bubbles, glow for lights, lava and screens, matte for painted or
  plastic things and for food. Use at least two different finishes. motion: at most 3 moving parts,
  but when a moving thing is made of several parts (a balloon with a face), give every one of them the same motion.
- pattern with color2: stripes (level bands), swirl (candy cane), dots, checks. One or two patterned parts make a design; more make a mess.
- No text, logos or real brands. Nothing rude or gory."""


def design(ideas: list[tuple[str, str]]) -> list[Blueprint]:
    """One Blueprint per (name, look), in the same order."""
    if not ideas:
        return []
    listing = "\n".join(f"{i + 1}. {name}: {look}" for i, (name, look) in enumerate(ideas))
    problem = ""
    for _ in range(2):
        got = llm.structured(SYSTEM, f"Design these {len(ideas)} objects, in this order:\n{listing}{problem}", Blueprints).designs
        thin = [b.name for b in got if len(b.parts) < MIN_PARTS]
        if len(got) == len(ideas) and not thin:
            for b, (name, _look) in zip(got, ideas):
                b.name, b.parts = name, b.parts[:MAX_PARTS]
            return got
        problem = f"\n\nYour last answer had {len(got)} designs and these had too few parts: {thin}. Return exactly {len(ideas)} detailed designs."
        print(f"[designer] retrying: {len(got)} of {len(ideas)} designs, {len(thin)} too thin")
    raise RuntimeError("could not design the custom builds for this episode")
