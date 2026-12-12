"""Input/output guardrails.

Input:  length cap + Llama Prompt Guard 2 (injection/jailbreak classifier on Groq).
Output: deterministic citation validation: every [[book:number]] tag must be a hadith that was
        actually retrieved for this turn; anything else is stripped and counted (fabrication metric).
"""
from __future__ import annotations

import logging
import re
from functools import lru_cache

import httpx

from isnad.config import get_settings

log = logging.getLogger(__name__)
MAX_INPUT_CHARS = 2000
INJECTION_THRESHOLD = 0.8
TAG = re.compile(r"\[\[([a-z]+:[0-9]+(?:\.[0-9]+)?)\]\]")


@lru_cache
def _http() -> httpx.Client:
    return httpx.Client(timeout=8)


def injection_score(text: str) -> float:
    """Probability the text is a prompt injection / jailbreak. Fails open (0.0) on API errors,
    because the downstream citation check still prevents fabricated hadith from reaching users."""
    s = get_settings()
    try:
        r = _http().post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {s.groq_api_key}"},
            json={"model": s.prompt_guard_model, "messages": [{"role": "user", "content": text[:MAX_INPUT_CHARS]}]},
        )
        r.raise_for_status()
        return float(r.json()["choices"][0]["message"]["content"].strip())
    except (httpx.HTTPError, ValueError, KeyError) as e:
        log.warning("prompt guard unavailable: %s", e)
        return 0.0


def check_input(text: str) -> tuple[bool, str | None, float]:
    """Returns (allowed, reason, injection_score)."""
    if not text.strip():
        return False, "empty", 0.0
    if len(text) > MAX_INPUT_CHARS:
        return False, "too_long", 0.0
    score = injection_score(text)
    if score >= INJECTION_THRESHOLD:
        return False, "injection", score
    return True, None, score


def cited_ids(answer: str) -> list[str]:
    return list(dict.fromkeys(TAG.findall(answer)))


def enforce_citations(answer: str, allowed: set[str]) -> tuple[str, list[str], list[str]]:
    """Strip tags not in `allowed`. Returns (clean_answer, valid_ids, removed_ids)."""
    ids = cited_ids(answer)
    bad = [i for i in ids if i not in allowed]
    for i in bad:
        answer = answer.replace(f"[[{i}]]", "")
    return answer, [i for i in ids if i in allowed], bad
