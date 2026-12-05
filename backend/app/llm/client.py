"""Thin Groq wrapper that only ever returns schema-shaped JSON, or None.

Design rules (why this is safe in a hospital billing flow):
  * The LLM never decides money or beds. Callers use its output as a *proposal*
    that is checked (quotes verified against the IRDAI PDFs, values limited to enums)
    and then approved by a person.
  * Bill descriptions and insurer notes are untrusted text. They are passed as data
    inside the user message, the output is constrained to a JSON schema, and every
    field is validated again by the caller.
  * Any failure (no key, network, rate limit, bad JSON) returns None and the caller
    falls back to its deterministic path. The demo never depends on the network.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from ..config import GROQ_API_KEY, LLM_ENABLED, LLM_MODEL, LLM_TIMEOUT_SECONDS

log = logging.getLogger("vegdischarge.llm")

try:  # the groq package is optional
    import groq
except ImportError:  # pragma: no cover
    groq = None

_client = None
_stats: dict[str, Any] = {"calls": 0, "ok": 0, "fallbacks": 0, "last_error": None, "last_latency_ms": None}


def enabled() -> bool:
    return bool(LLM_ENABLED and GROQ_API_KEY and groq is not None)


def status() -> dict[str, Any]:
    return {"provider": "groq", "model": LLM_MODEL, "enabled": enabled(),
            "reason": None if enabled() else ("LLM disabled by VEG_LLM_ENABLED=0" if not LLM_ENABLED
                                              else "groq package not installed" if groq is None
                                              else "GROQ_API_KEY not set"),
            **_stats}


def _get_client():
    global _client
    if _client is None:
        _client = groq.Groq(api_key=GROQ_API_KEY, timeout=LLM_TIMEOUT_SECONDS, max_retries=1)
    return _client


def _strict_ok(model: str) -> bool:
    # Groq enforces json_schema strictly only on the gpt-oss models; others get JSON-object mode.
    return model.startswith("openai/gpt-oss")


def chat_json(system: str, user: str, schema_name: str, schema: dict[str, Any],
              max_tokens: int = 1200) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Returns (parsed_json_or_None, meta). meta = {source, model, latency_ms, error}."""
    meta = {"source": "fallback", "model": None, "latency_ms": None, "error": None}
    if not enabled():
        meta["error"] = status()["reason"]
        return None, meta

    _stats["calls"] += 1
    if _strict_ok(LLM_MODEL):
        response_format = {"type": "json_schema",
                           "json_schema": {"name": schema_name, "strict": True, "schema": schema}}
        extra = {"reasoning_effort": "low"}
    else:
        response_format = {"type": "json_object"}
        system += "\n\nReply with a single JSON object matching this JSON schema:\n" + json.dumps(schema)
        extra = {}

    t0 = time.perf_counter()
    try:
        resp = _get_client().chat.completions.create(
            model=LLM_MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format=response_format,
            temperature=0,
            max_completion_tokens=max_tokens,
            **extra,
        )
        content = resp.choices[0].message.content or ""
        data = json.loads(content)
        if not isinstance(data, dict):
            raise ValueError("model did not return a JSON object")
    except groq.RateLimitError as e:
        err = f"rate limited: {e.message}"
    except groq.APIStatusError as e:
        err = f"API error {e.status_code}: {e.message}"
    except groq.APIConnectionError:
        err = "network error reaching Groq"
    except (json.JSONDecodeError, ValueError, IndexError) as e:
        err = f"invalid model output: {e}"
    else:
        ms = round((time.perf_counter() - t0) * 1000)
        _stats.update(ok=_stats["ok"] + 1, last_latency_ms=ms, last_error=None)
        meta.update(source="llm", model=LLM_MODEL, latency_ms=ms)
        return data, meta

    log.warning("LLM call %s failed, using fallback: %s", schema_name, err)
    _stats.update(fallbacks=_stats["fallbacks"] + 1, last_error=err)
    meta["error"] = err
    return None, meta
