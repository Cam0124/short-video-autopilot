"""Times scenes to the voiceover, burns word-by-word captions and mixes the final video."""
from __future__ import annotations

import random
import subprocess
from pathlib import Path

from .config import ROOT, Niche
from .visuals import FPS, H, W, build_scene
from .voice import Word, duration

CAPTION_GROUP = 3
MIN_SECONDS = 61.5


def scene_spans(scenes, words: list[Word], total: float) -> list[tuple[float, float]]:
    starts, i = [], 0
    for s in scenes:
        starts.append(words[min(i, len(words) - 1)].start if words else 0.0)
        i += len(s.narration.split())
    starts[0] = 0.0
    ends = starts[1:] + [total]
    return [(a, max(b, a + 0.5)) for a, b in zip(starts, ends)]


def _ass_color(hex_color: str, alpha: str = "00") -> str:
    h = hex_color.lstrip("#")
    return f"&H{alpha}{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def _ts(t: float) -> str:
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def _esc(s: str) -> str:
    return s.replace("\\", "").replace("{", "(").replace("}", ")")


def write_ass(niche: Niche, scenes, kinds, spans, words: list[Word], out: Path, extra=None) -> None:
    hi = _ass_color(niche.caption_color)
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Cap,Inter Black,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,3,2,80,80,620,1",
        "Style: Head,Inter Black,70,&H00FFFFFF,&H00FFFFFF,&H00000000,&HA0000000,-1,0,0,0,100,100,0,0,3,18,0,8,90,90,290,1",
        "Style: Choice,Inter Black,96,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,-1,0,0,0,100,100,0,0,3,26,0,5,60,60,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    # word-by-word captions: groups of 3, active word highlighted and popped
    for g in range(0, len(words), CAPTION_GROUP):
        group = words[g:g + CAPTION_GROUP]
        group_end = words[g + CAPTION_GROUP].start if g + CAPTION_GROUP < len(words) else group[-1].end + 0.4
        for k, w in enumerate(group):
            end = group[k + 1].start if k + 1 < len(group) else group_end
            parts = []
            for j, other in enumerate(group):
                word = _esc(other.text.upper())
                if j == k:
                    parts.append(f"{{\\c{hi}\\fscx112\\fscy112}}{word}{{\\c&H00FFFFFF&\\fscx100\\fscy100}}")
                else:
                    parts.append(word)
            lines.append(f"Dialogue: 0,{_ts(w.start)},{_ts(end)},Cap,,0,0,0,,{' '.join(parts)}")
    # headline banner on footage scenes (cards already show their text)
    for scene, kind, (a, b) in zip(scenes, kinds, spans):
        if kind == "footage" and scene.on_screen_text:
            lines.append(f"Dialogue: 1,{_ts(a)},{_ts(b)},Head,,0,0,0,,{{\\fad(150,150)}}{_esc(scene.on_screen_text.upper())}")
    lines += extra or []
    out.write_text("\n".join(lines) + "\n")


def _pick_music() -> Path | None:
    tracks = [p for p in (ROOT / "assets" / "music").glob("*") if p.suffix.lower() in {".mp3", ".m4a", ".wav"}]
    return random.choice(tracks) if tracks else None


def build_video(niche: Niche, script, words: list[Word], voice_mp3: Path, workdir: Path, overlays=None) -> Path:
    """overlays: optional callable(total_seconds) -> extra ASS event lines."""
    # TikTok Creator Rewards only counts videos of 60s+, so never end before 61.5s
    total = max(duration(voice_mp3) + 0.6, MIN_SECONDS)
    spans = scene_spans(script.scenes, words, total)
    built = [build_scene(niche, s, i, b - a, workdir) for i, (s, (a, b)) in enumerate(zip(script.scenes, spans))]
    clips = [c for c, _ in built]
    kinds = [k for _, k in built]

    concat_list = workdir / "concat.txt"
    concat_list.write_text("".join(f"file '{c.name}'\n" for c in clips))
    silent = workdir / "visual.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list),
                    "-c", "copy", str(silent)], check=True, cwd=workdir)

    ass = workdir / "captions.ass"
    write_ass(niche, script.scenes, kinds, spans, words, ass, overlays(total) if overlays else None)

    final = workdir / "final.mp4"
    music = _pick_music()
    inputs = ["-i", str(silent), "-i", str(voice_mp3)]
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        audio = (f"[1:a]apad=whole_dur={total:.3f}[v];[2:a]volume=0.10[m];"
                 "[v][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
    else:
        audio = f"[1:a]apad=whole_dur={total:.3f}[a]"
    fonts_dir = "/usr/share/fonts/opentype/inter"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", *inputs,
        "-filter_complex", f"[0:v]ass={ass.name}:fontsdir={fonts_dir}[vid];{audio}",
        "-map", "[vid]", "-map", "[a]", "-t", f"{total:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", str(FPS), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(final),
    ], check=True, cwd=workdir)
    return final
