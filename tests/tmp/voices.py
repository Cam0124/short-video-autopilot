from pathlib import Path
from autopilot import voice
o = Path("samples"); o.mkdir(exist_ok=True)
t = Path("tests/tmp/sample_text.txt").read_text().strip()
for v in ("Puck", "Fenrir", "Sadachbia", "Laomedeia", "Zephyr"):
    try:
        voice.gemini(t, v, o / f"{v}.wav"); print(v, voice.duration(o / f"{v}.wav"))
    except Exception as e:
        print(v, e)
