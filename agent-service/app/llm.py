"""LLM client (Groq or Ollama). The LLM only writes text; it never computes numbers.

Every call takes a `fallback`: if the provider is "none", unreachable, slow or returns
something unusable, the fallback (template text) is returned and the run continues.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from . import config, tracing

log = logging.getLogger(__name__)

DEFAULT_MODELS = {"groq": "llama-3.3-70b-versatile", "ollama": "llama3.2"}
SYSTEM_PROMPT = (
    "You are a senior data engineer helping onboard a new dataset into a data platform. "
    "You receive facts computed by code. Never invent or change numbers: only use the numbers given. "
    "Write clear, short, professional English. Answer with a single JSON object and nothing else."
)


def model_name() -> str:
    return config.LLM_MODEL or DEFAULT_MODELS.get(config.LLM_PROVIDER, "none")


def available() -> bool:
    if config.LLM_PROVIDER == "groq":
        return bool(config.GROQ_API_KEY)
    return config.LLM_PROVIDER == "ollama"


async def _call_groq(messages: list[dict]) -> tuple[str, dict[str, int]]:
    async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT) as client:
        resp = await client.post(
            config.GROQ_URL,
            headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"},
            json={
                "model": model_name(),
                "messages": messages,
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
            },
        )
        resp.raise_for_status()
        data = resp.json()
    usage = data.get("usage") or {}
    return data["choices"][0]["message"]["content"], {
        "input": int(usage.get("prompt_tokens", 0)),
        "output": int(usage.get("completion_tokens", 0)),
    }


async def _call_ollama(messages: list[dict]) -> tuple[str, dict[str, int]]:
    async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT) as client:
        resp = await client.post(
            f"{config.OLLAMA_URL.rstrip('/')}/api/chat",
            json={"model": model_name(), "messages": messages, "stream": False, "format": "json",
                  "options": {"temperature": 0.2}},
        )
        resp.raise_for_status()
        data = resp.json()
    return data["message"]["content"], {
        "input": int(data.get("prompt_eval_count", 0)),
        "output": int(data.get("eval_count", 0)),
    }


def _parse_json(text: str) -> dict[str, Any]:
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)  # tolerate ```json fences or chatter
    return json.loads(m.group(0) if m else text)


async def complete_json(task: str, facts: dict[str, Any], fallback: dict[str, Any],
                        name: str = "llm") -> dict[str, Any]:
    """Ask the LLM for a JSON object. Keys missing from the answer are taken from `fallback`.

    Returns the merged dict plus `_source` = "llm" or "template".
    """
    if not available():
        return {**fallback, "_source": "template"}
    with tracing.span(name, as_type="generation", input={"task": task, "facts": facts}) as gen:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{task}\n\nFACTS (JSON):\n{json.dumps(facts, default=str)[:12000]}"},
        ]
        try:
            caller = _call_groq if config.LLM_PROVIDER == "groq" else _call_ollama
            text, usage = await caller(messages)
            answer = _parse_json(text)
            if not isinstance(answer, dict):
                raise ValueError("LLM answer is not a JSON object")
        except Exception as exc:
            log.warning("LLM call %s failed, using template text: %s", name, exc)
            tracing.update_observation(gen, level="WARNING", status_message=f"fallback: {exc}"[:500],
                                       model=model_name())
            return {**fallback, "_source": "template"}
        tracing.update_observation(gen, model=model_name(), output=answer, usage_details=usage)
        merged = {**fallback}
        for key, value in answer.items():
            if key in fallback and value not in (None, "", [], {}):
                # keep the fallback's type (e.g. dict of column descriptions)
                if isinstance(fallback[key], dict) and isinstance(value, dict):
                    merged[key] = {**fallback[key], **{k: str(v) for k, v in value.items() if v}}
                elif isinstance(fallback[key], list) and isinstance(value, list):
                    merged[key] = [str(v) for v in value if v]
                elif isinstance(fallback[key], str):
                    merged[key] = str(value)
        merged["_source"] = "llm"
        merged["_tokens"] = usage
        return merged
