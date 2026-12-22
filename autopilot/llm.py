"""One call for structured text generation.

Uses Claude when ANTHROPIC_API_KEY is set, otherwise Gemini's free tier
(GEMINI_API_KEY). Set LLM_PROVIDER=gemini or claude to force one.
"""
from __future__ import annotations

import copy
import time
import json
from typing import TypeVar

import requests
from pydantic import BaseModel

from .config import env

T = TypeVar("T", bound=BaseModel)
CLAUDE_MODEL = "claude-opus-5-5"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


# set by writer.py: answers (system, user, schema) itself instead of calling a provider
ANSWER = None


def provider() -> str:
    forced = env("LLM_PROVIDER")
    if forced:
        return forced
    if env("ANTHROPIC_API_KEY"):
        return "claude"
    if env("GEMINI_API_KEY"):
        return "gemini"
    raise RuntimeError("Set ANTHROPIC_API_KEY or GEMINI_API_KEY to write scripts")


def structured(system: str, user: str, model_cls: type[T], effort: str = "high") -> T:
    if ANSWER:
        text = ANSWER(system, user, _inline_refs(model_cls.model_json_schema()))
        return model_cls.model_validate_json(text)
    if provider() == "claude":
        return _claude(system, user, model_cls, effort)
    return _gemini(system, user, model_cls)


def text_json(system: str, user: str, effort: str = "low") -> dict:
    """Free-form JSON answer (for small helper tasks)."""
    if ANSWER:
        return json.loads(ANSWER(system, user, None))
    if provider() == "claude":
        import anthropic
        client = anthropic.Anthropic()
        r = client.beta.messages.create(
            model=CLAUDE_MODEL, max_tokens=4000, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config={"effort": effort}, system=system, messages=[{"role": "user", "content": user}],
        )
        text = "".join(b.text for b in r.content if b.type == "text")
    else:
        text = _gemini_raw(system, user, None)
    return json.loads(text[text.find("{"): text.rfind("}") + 1])


def _claude(system: str, user: str, model_cls: type[T], effort: str) -> T:
    import anthropic
    client = anthropic.Anthropic()
    response = client.beta.messages.parse(
        model=CLAUDE_MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": effort},
        system=system,
        messages=[{"role": "user", "content": user}],
        output_format=model_cls,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"Generation stopped: {response.stop_reason}")
    return response.parsed_output


def _inline_refs(schema: dict) -> dict:
    """Gemini wants a self-contained schema: replace $ref with the definition."""
    defs = schema.get("$defs", {})

    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(copy.deepcopy(defs[node["$ref"].split("/")[-1]]))
            out = {k: walk(v) for k, v in node.items()
                   if k != "$defs" and not (k in ("title", "default") and not isinstance(v, dict))}
            if node.get("type") == "object" and "properties" in out:
                out["required"] = list(out["properties"])  # Gemini silently skips optional fields
            return out
        if isinstance(node, list):
            return [walk(x) for x in node]
        return node

    return walk(schema)


class _Busy:
    """Stands in for a response when Gemini times out or drops the connection, so it is retried like a 503."""
    status_code, ok = 503, False

    def raise_for_status(self):
        raise RuntimeError("Gemini timed out or dropped the connection several times")


def _gemini_post(model: str, body: dict, headers: dict):
    try:
        return _gemini_post_once(model, body, headers)
    except (requests.Timeout, requests.ConnectionError) as exc:
        print(f"[llm] {model}: {type(exc).__name__}")
        return _Busy()


def _gemini_post_once(model: str, body: dict, headers: dict) -> requests.Response:
    r = requests.post(GEMINI_URL.format(model=model), headers=headers, json=body, timeout=200)
    if r.status_code == 400 and "responseFormat" in body.get("generationConfig", {}):  # older field names
        schema = body["generationConfig"]["responseFormat"]["text"]["schema"]
        body = {**body, "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema}}
        r = requests.post(GEMINI_URL.format(model=model), headers=headers, json=body, timeout=200)
    return r


def _backup_models(headers: dict, primary: str) -> list[str]:
    """Other text 'flash' models this key can use, for when the main one is overloaded."""
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models", headers=headers,
                         params={"pageSize": 200}, timeout=30)
        names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
    except Exception:
        return []
    bad = ("tts", "image", "live", "audio", "embedding", "robotics", "computer")
    names = [n for n in names if "flash" in n and n != primary and not any(b in n for b in bad)]
    # newest first; "lite" models have their own quota, so they come last as a final resort
    ver = lambda n: [int(x) for x in __import__("re").findall(r"\d+", n)[:2]]
    return sorted(names, key=lambda n: ("lite" in n, "preview" in n or "exp" in n, [-v for v in ver(n)]))[:8]


_WORKING: str | None = None   # the model that last answered; used first for the rest of the run
_DEAD: set[str] = set()        # models that answered 404 or used up their daily quota this run
_RETRY = (429, 500, 502, 503, 504)


def _quota_ids(r) -> list[str]:
    """quotaId values from a 429 body, e.g. GenerateRequestsPerDayPerProjectPerModel-FreeTier."""
    try:
        details = r.json().get("error", {}).get("details", [])
        return [v.get("quotaId", "") for d in details for v in d.get("violations", []) if v.get("quotaId")]
    except Exception:
        return []


def _quota_gone(r) -> bool:
    """A 429 for a DAILY quota: waiting won't help today, so switch model. Per-minute limits are just busy."""
    if r.status_code != 429 or "quota" not in (getattr(r, "text", "") or "").lower():
        return False
    ids = _quota_ids(r)
    if ids:
        print(f"[llm] quota hit: {', '.join(ids)}")
        return any("PerDay" in q for q in ids)
    return True


def _gemini_raw(system: str, user: str, schema: dict | None) -> str:
    global _WORKING
    primary = env("GEMINI_TEXT_MODEL", "gemini-3.8-flash")
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {},
    }
    if schema:
        body["generationConfig"]["responseFormat"] = {"text": {"mimeType": "APPLICATION_JSON", "schema": schema}}
    headers = {"x-goog-api-key": env("GEMINI_API_KEY"), "Content-Type": "application/json"}
    short = env("LLM_PATIENCE") == "short"
    # Busy (503, or 429 without "quota"): wait and retry, about 6 minutes at most (1 for comment replies).
    # Daily quota used up (429 "quota") or missing model (404): skip straight to another flash model.
    waits = (0, 20, 40) if short else (0, 30, 60, 120, 150)
    model = _WORKING or primary
    r = None
    if model not in _DEAD:
        for wait in waits:
            time.sleep(wait)
            r = _gemini_post(model, body, headers)
            if r.ok:
                _WORKING = model
                break
            if _quota_gone(r) or r.status_code == 404:
                _DEAD.add(model)
                print(f"[llm] {model} answered {r.status_code} (daily quota or missing): switching model")
                break
            if r.status_code not in _RETRY:
                break
            print(f"[llm] {model} answered {r.status_code}, retrying")
    if r is None or (r.status_code in _RETRY + (404,) and not r.ok):
        for rnd in range(1 if short else 3):  # a few passes over the backups, a minute apart
            for alt in [m for m in [primary] + _backup_models(headers, primary) if m not in _DEAD and m != model or rnd]:
                if alt in _DEAD:
                    continue
                print(f"[llm] trying {alt}")
                r = _gemini_post(alt, body, headers)
                if r.ok:
                    _WORKING = alt
                    break
                print(f"[llm] {alt} answered {r.status_code}: {(getattr(r, 'text', '') or '')[:160]}")
                if _quota_gone(r) or r.status_code == 404:
                    _DEAD.add(alt)
            if r is not None and r.ok:
                break
            time.sleep(60)
    if r is None:
        raise RuntimeError("Every Gemini model is out of quota for today")
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def _gemini(system: str, user: str, model_cls: type[T]) -> T:
    schema = _inline_refs(model_cls.model_json_schema())
    text = _gemini_raw(system, user, schema)
    return model_cls.model_validate_json(text[text.find("{"): text.rfind("}") + 1])
