"""Collects fresh topic candidates from RSS feeds and Hacker News."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass

import requests

from . import state
from .config import Niche

UA = {"User-Agent": "short-video-autopilot/1.0"}


@dataclass
class Candidate:
    title: str
    url: str
    summary: str
    source: str


def _rss(url: str, limit: int = 15) -> list[Candidate]:
    try:
        r = requests.get(url, headers=UA, timeout=20)
        r.raise_for_status()
        root = ET.fromstring(r.content)
    except Exception as exc:  # a dead feed should never stop the run
        print(f"[topics] skip {url}: {exc}")
        return []
    out = []
    # RSS <item> and Atom <entry>
    items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    for it in items[:limit]:
        def text(tag):
            el = it.find(tag)
            if el is None:
                el = it.find("{http://www.w3.org/2005/Atom}" + tag)
            return (el.text or "").strip() if el is not None and el.text else ""
        link = text("link")
        if not link:
            el = it.find("{http://www.w3.org/2005/Atom}link")
            link = el.get("href", "") if el is not None else ""
        summary = text("description") or text("summary")
        out.append(Candidate(text("title"), link, summary[:400], url))
    return out


def _hacker_news(limit: int = 30) -> list[Candidate]:
    try:
        ids = requests.get("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=20).json()[:limit]
    except Exception as exc:
        print(f"[topics] skip hacker news: {exc}")
        return []
    out = []
    for i in ids:
        try:
            item = requests.get(f"https://hacker-news.firebaseio.com/v0/item/{i}.json", timeout=10).json()
        except Exception:
            continue
        if item and item.get("title"):
            out.append(Candidate(item["title"], item.get("url", ""), "", "hackernews"))
    return out


def gather(niche: Niche, max_candidates: int = 40) -> list[Candidate]:
    candidates: list[Candidate] = []
    for feed in niche.topic_feeds:
        if feed == "hackernews":
            candidates += _hacker_news()
        else:
            candidates += _rss(feed)
    seen = {state.normalize(t) for t in state.covered_titles(niche.slug)}
    unique, keys = [], set()
    for c in candidates:
        k = state.normalize(c.title)
        if not k or k in keys or k in seen:
            continue
        keys.add(k)
        unique.append(c)
    return unique[:max_candidates]
