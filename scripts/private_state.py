"""Keeps the story state and the viewers' names out of the public repository.

  python scripts/private_state.py pull    newest saved copy -> state/
  python scripts/private_state.py push    state/ -> a new saved copy (workflows only)

The copies are files on one draft release, "private-state". GitHub shows draft releases only to accounts that can write to the
repository. The last KEEP copies stay as a history. Needs the gh command line tool, signed in with write access."""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "private-state"
KEEP = 30


def gh(*args: str) -> bytes:
    return subprocess.run(["gh", "api", *args], check=True, capture_output=True, cwd=ROOT).stdout


def release(create: bool = False) -> dict | None:
    for page in range(1, 11):
        got = json.loads(gh(f"repos/{{owner}}/{{repo}}/releases?per_page=100&page={page}"))
        for r in got:
            if r["name"] == NAME:
                if not r["draft"]:
                    sys.exit(f"the {NAME} release is not a draft, so anyone could read it: make it a draft again")
                return r
        if len(got) < 100:
            break
    if not create:
        return None
    return json.loads(gh("-X", "POST", "repos/{owner}/{repo}/releases", "-f", f"tag_name={NAME}", "-f", f"name={NAME}", "-F", "draft=true",
                         "-f", "body=Saved by scripts/private_state.py. Never publish or delete this draft: it holds the island's story."))


def files() -> dict[str, Path]:
    """Asset name -> file, one pair for every niche."""
    slugs = [p.stem for p in (ROOT / "niches").glob("*.yaml")]
    return {f"{kind}.{s}": ROOT / "state" / sub / f"{s}.json" for s in slugs for kind, sub in (("story", ""), ("brief", "brief"))}


def copies(rel: dict, name: str) -> list[dict]:
    """Saved copies of one file, newest first. A copy whose upload broke off doesn't count."""
    return sorted((a for a in rel["assets"] if a["name"].startswith(name + ".2") and a["state"] == "uploaded"), key=lambda a: a["name"], reverse=True)


def pull() -> None:
    """Fails rather than going on without the story: with no state the show would start over at Day 1."""
    rel = release()
    if rel is None:
        if all(p.exists() for n, p in files().items() if n.startswith("story.")):
            return print("[state] nothing saved yet: using the copy in git")
        sys.exit(f"no {NAME} release found (or no write access)")
    for name, path in files().items():
        found = copies(rel, name)
        if not found:
            if name.startswith("story."):
                if "\nstart_fresh: true" not in (ROOT / "niches" / f"{path.stem}.yaml").read_text():
                    sys.exit(f"no saved copy of {name}")
                path.write_text('{"videos": []}')  # a new island: its first run saves the first copy
                print(f"[state] {name} starts fresh")
            continue
        data = gh("-H", "Accept: application/octet-stream", f"repos/{{owner}}/{{repo}}/releases/assets/{found[0]['id']}")
        json.loads(data)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        print(f"[state] {found[0]['name']}")


def push() -> None:
    rel = release(create=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    for name, path in files().items():
        if not path.exists():
            continue
        json.loads(path.read_text())
        old = copies(rel, name)
        if old and gh("-H", "Accept: application/octet-stream", f"repos/{{owner}}/{{repo}}/releases/assets/{old[0]['id']}") == path.read_bytes():
            continue
        url = rel["upload_url"].split("{")[0]
        gh("-X", "POST", f"{url}?name={name}.{stamp}.json", "-H", "Content-Type: application/json", "--input", str(path))
        print(f"[state] saved {name}.{stamp}.json")
        for a in old[KEEP - 1:]:
            gh("-X", "DELETE", f"repos/{{owner}}/{{repo}}/releases/assets/{a['id']}")


if __name__ == "__main__":
    what = sys.argv[1:]
    try:
        {("pull",): pull, ("push",): push}[tuple(what)]()
    except KeyError:
        sys.exit(__doc__)
    except subprocess.CalledProcessError as exc:
        sys.exit(f"[state] GitHub said: {exc.stderr.decode()[:300]}")
