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
    if provider() == "claude":
        return _claude(system, user, model_cls, effort)
    return _gemini(system, user, model_cls)


def text_json(system: str, user: str, effort: str = "low") -> dict:
    """Free-form JSON answer (for small helper tasks)."""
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
    return sorted(names, key=lambda n: ("preview" in n or "exp" in n, "lite" in n, n), reverse=False)[:4]


def _gemini_raw(system: str, user: str, schema: dict | None) -> str:
    model = env("GEMINI_TEXT_MODEL", "gemini-3.8-flash")
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {},
    }
    if schema:
        body["generationConfig"]["responseFormat"] = {"text": {"mimeType": "APPLICATION_JSON", "schema": schema}}
    headers = {"x-goog-api-key": env("GEMINI_API_KEY"), "Content-Type": "application/json"}
    # Gemini often answers 503 (overloaded) or 429 (busy): wait and retry, then try another flash model
    r = None
    # about 6 minutes of patience per call; a failed run is retried later anyway, and long waits burn
    # GitHub minutes. LLM_PATIENCE=short (comment replies) gives up after about a minute.
    waits = (0, 20, 40) if env("LLM_PATIENCE") == "short" else (0, 30, 60, 120, 150)
    for wait in waits:
        time.sleep(wait)
        r = _gemini_post(model, body, headers)
        if r.status_code not in (429, 500, 502, 503, 504):
            break
        print(f"[llm] {model} answered {r.status_code}, retrying")
    if r.status_code in (429, 500, 502, 503, 504) and env("LLM_PATIENCE") != "short":
        for alt in _backup_models(headers, model):
            print(f"[llm] trying {alt}")
            r = _gemini_post(alt, body, headers)
            if r.ok:
                break
            print(f"[llm] {alt} answered {r.status_code}: {getattr(r, 'text', '')[:200]}")
            time.sleep(10)
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def _gemini(system: str, user: str, model_cls: type[T]) -> T:
    schema = _inline_refs(model_cls.model_json_schema())
    text = _gemini_raw(system, user, schema)
    return model_cls.model_validate_json(text[text.find("{"): text.rfind("}") + 1])
