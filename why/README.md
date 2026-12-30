# The Why Department

The explainer channel: questions, some silly and some sensible, answered in half a minute with glossy toys (and fluffy ducks). Separate from the island in every way that matters: own folder, own workflow (`why.yml`), own token (`YT_REFRESH_TOKEN_WHY`).

An episode is three files. They stay out of this public repository until the video is out.

- `<name>.json`: `title`, `description`, `tags`, `strong` (words to colour) and `lines`, a list of `[shot, text, pause after]`
- `<name>.py`: the 3D shots, made with `kit.py`
- `<name>_film.py`: `sounds(add, k)` and `cards(card, t, k)`, used by `film.py`

Make one, watch the whole video, compare neighbouring frames, then post:

    gh workflow run why.yml -f action=make -f name=<name> -f episode="$(tar cz <name>.json <name>.py <name>_film.py | base64 -w0)"
    gh workflow run why.yml -f action=post -f name=<name> -f when=<publish time, UTC>

Posting with a time also schedules the video on the channel's Facebook Page, through Zernio (`facebook.py`). The log shows the Facebook post id: taking a video off YouTube's schedule (`hold`) needs `-f action=facebook-hold -f name=<that id>` too.

A new voice doesn't need a new render: `-f action=sound -f voices=Puck` with the same `name` and `episode` puts the recording from `voice-<name>` under the finished pictures.

`kit.py` builds every model once (`--build`) and the render machines share it. Built separately, trees and fur differ a little on each machine and seem to boil.

A render is shared out in about 96 short jobs (`split.py`): 18 machines at a time when it starts between 22:30 and 10:30 UTC, 12 otherwise, so the island episodes and small checks always get machines. If only render jobs fail, `retry.yml` runs those again once and the finished parts are kept.
