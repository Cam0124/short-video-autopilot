"""One call for structured text generation.

Uses Claude when ANTHROPIC_API_KEY is set, otherwise Gemini's free tier
(GEMINI_API_KEY). Set LLM_PROVIDER=gemini or claude to force one.
"""
from __future__ import annotations

import copy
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
            return {k: walk(v) for k, v in node.items()
                    if k != "$defs" and not (k in ("title", "default") and not isinstance(v, dict))}
        if isinstance(node, list):
            return [walk(x) for x in node]
        return node

    return walk(schema)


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
    r = requests.post(GEMINI_URL.format(model=model), headers=headers, json=body, timeout=300)
    if r.status_code == 400 and schema:  # older field names
        body["generationConfig"] = {"responseMimeType": "application/json", "responseJsonSchema": schema}
        r = requests.post(GEMINI_URL.format(model=model), headers=headers, json=body, timeout=300)
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def _gemini(system: str, user: str, model_cls: type[T]) -> T:
    schema = _inline_refs(model_cls.model_json_schema())
    text = _gemini_raw(system, user, schema)
    return model_cls.model_validate_json(text[text.find("{"): text.rfind("}") + 1])
