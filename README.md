# Short Video Autopilot

Makes and posts 60-75 second vertical videos for niche accounts, twice a day each, with no one at a computer.

Formats: `series` (comments decide what happens next, see `niches/tiny-island.yaml`) and `explainer` (see `niches/inactive/`). Move a yaml into `niches/` to turn that account on.

**3D island series** (`renderer: world3d`): the island is a real 3D world (`render3d/`, three.js in headless Chrome, free)
that is saved in `state/` and grows every episode. The script is ~25 short beats, each one a camera shot plus what happens
(build, coins, storm, crows...). On top: a game HUD (day, coins, villagers, buildings, kingdom bar), one-word pop captions,
pop badges, the most liked comment and the question at the end.

Who controls what:
- The show runs the plot (`autopilot/plot.py`): a threat builds for six episodes (about three days), attacks in the seventh and is settled in
  the eighth. The first one is the crow invasion.
  What viewers built against it decides the outcome. A red bar counts down to the attack.
- Viewers control what gets built (`autopilot/viewers.py`): every episode ends on an open question, and the most
  liked idea in the comments always gets built, whatever it is.
- Subscribers become villagers with their name overhead. YouTube only names people whose subscriptions are public, so anyone
  else can comment "add me". Until then they are villagers without a name.
- Each island belongs to the platforms in `villagers_from`: viewers from anywhere else never become villagers or get named there.
- Names and comments are screened first. Whatever isn't cleared never reaches the script or the screen.
- The rules are said in every episode (`RULES` in `autopilot/island.py`).

The look lives in `render3d/`: `look.js` (light, sky, water, clouds, materials), `props.js` (models), `world.js` (island, characters, events, cameras).
Claude writes the episodes in a scheduled session, see [WRITING.md](WRITING.md); Gemini writes when no script arrives.
The narrator is a Gemini voice (`gemini_voice` in the niche yaml, free tier) with Kokoro as the backup; a small speech recognizer times
every word so captions land on the voice.
Besides the 21 ready-made buildings, each episode can add custom builds (an asparagus house, a toilet castle): the LLM designs them
from simple 3D shapes (`autopilot/designer.py`) and they stay on the island.

```
topics (RSS, Hacker News) -> script (Claude) -> voice (ElevenLabs) -> visuals (Gemini Omni clip, Pexels stock, animated cards)
  -> word-by-word captions + music (FFmpeg) -> review issue on GitHub (first weeks) -> Upload-Post schedules on TikTok, YouTube, Instagram, Facebook, X
```

## How it runs

- `.github/workflows/produce.yml` runs at 5 AM and 4 PM Denver time and makes one video per niche.
- While a niche is in its review period (`review_until` in its yaml), each video becomes a GitHub issue with the script and a link to the video. Reply on the issue:
  - `/approve` schedules it for the next posting slot
  - `/now` posts it right away
  - `/skip` drops it
- After `review_until`, videos schedule themselves. GitHub emails you every issue, so you can watch from your phone.
- `state/<niche>.json` remembers every topic so nothing repeats. It and `state/brief/` hold the coming plot and viewers' names, so they live in a draft
  release that only accounts with write access can see (`scripts/private_state.py`), as do the finished videos.

## Is it working?

`.github/workflows/stats.yml` records views, likes, comments and subscribers every day in `state/stats/<niche>.json`
and prints a verdict in the run summary. Videos count once they are 3 days old:

- **too early**: fewer than 10 videos have counted
- **keep**: median of 1,000+ views, or one video at 10,000+
- **change**: 20+ videos, median under 300, none reached 2,000, and views aren't rising
- **improve**: anything in between; fix hooks and pacing before switching niche

`.github/workflows/research.yml` runs every Monday and saves the most-viewed recent Shorts from similar channels
in `state/research/<niche>.json`, using the `research_queries` in the niche yaml.

## One-time setup

**Free version (Instagram + YouTube):** follow [SETUP.md](SETUP.md). The paid options below are optional upgrades.

### Paid upgrades

1. **Accounts**: one set per niche on TikTok, YouTube, Instagram (professional account linked to a Facebook Page), Facebook Page, and X.
2. **Upload-Post** (upload-post.com): make one profile per niche (names must match `upload_post_profile` in each niche yaml) and connect that niche's accounts to it.
3. **API keys**, added under GitHub repo Settings > Secrets and variables > Actions:
   | Secret | Where |
   | --- | --- |
   | `ANTHROPIC_API_KEY` | platform.claude.com |
   | `ELEVENLABS_API_KEY` | elevenlabs.io > Profile > API keys |
   | `GEMINI_API_KEY` | aistudio.google.com > Get API key (billing on) |
   | `PEXELS_API_KEY` | pexels.com/api (free) |
   | `UPLOAD_POST_API_KEY` | upload-post.com > API keys |
4. **Voices**: pick a voice per niche in ElevenLabs and paste its voice id into `voice_id` in `niches/<niche>.yaml`.
5. **Music** (optional): the island series makes its own sound effects and music (`autopilot/sound.py`). To use real tracks instead of the made-up music, drop royalty-free ones you have a license for into `assets/music/`.

## Adding a niche

Copy a file in `niches/`, change the name, description, feeds, colors, voice and Upload-Post profile. The workflows pick it up automatically.

## Running locally

```
pip install -r requirements.txt
python -m autopilot produce --niche ai-tools --no-publish          # needs ANTHROPIC_API_KEY
python -m autopilot produce --niche ai-tools --script-file tests/sample_script.json --no-publish   # no keys needed
cd render3d && npm ci && cd ..   # once, for the 3D island
python -m autopilot produce --niche tiny-island --script-file tests/sample_world_episode.json --no-publish
```

The 3D render takes about 6 minutes per minute of video on a 4-core machine (set `CHROME_PATH` if Playwright's own Chromium isn't installed).

Without keys it still renders: silent placeholder voice and text cards instead of footage.

## Platform rules this follows

- AI disclosure flags are set on every platform.
- Each video is a new researched topic with a varied hook, to stay clear of YouTube's "inauthentic content" and Meta's "unoriginal content" rules.
- Videos are 60s+ so they count for TikTok Creator Rewards.
- No bots for likes, follows or repeated comments.
