"""Chat-model factory with automatic provider fallback (Groq -> Gemini)."""
from __future__ import annotations

import os
from functools import lru_cache

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from isnad.config import get_settings


def _export_keys() -> None:
    s = get_settings()
    os.environ.setdefault("GROQ_API_KEY", s.groq_api_key)
    os.environ.setdefault("GOOGLE_API_KEY", s.google_api_key)
    os.environ.setdefault("LANGSMITH_API_KEY", s.langsmith_api_key)
    os.environ.setdefault("LANGSMITH_PROJECT", s.langsmith_project)


def _make(spec: str, temperature: float, reasoning: str | None = None) -> BaseChatModel:
    provider, model = spec.split(":", 1)
    kwargs = {}
    if reasoning and provider == "groq" and "gpt-oss" in model:
        kwargs["reasoning_effort"] = reasoning  # gpt-oss reasons by default; "low" cuts grader latency ~3x
    # Groq free tier = 8k tokens/min: retry (honours retry-after) before falling back to another provider
    retries = 6 if provider == "groq" else 2
    return init_chat_model(model, model_provider=provider, temperature=temperature, max_retries=retries, **kwargs)


_REASONING = {"main": "medium", "fast": "low", "judge": None, "verify": None}


@lru_cache
def get_llm(role: str = "main", temperature: float = 0.2):
    """role: main | fast | judge. Main/fast fall back to Gemini when Groq errors or rate-limits."""
    _export_keys()
    s = get_settings()
    spec = {"main": s.llm_main, "fast": s.llm_fast, "judge": s.llm_judge, "verify": s.llm_verify}[role]
    llm = _make(spec, temperature, _REASONING[role])
    if role == "judge":
        return llm
    return llm.with_fallbacks([_make(s.llm_fallback, temperature)])


def get_structured(schema, role: str = "main", temperature: float = 0.2):
    """Structured-output runnable for `schema` (pydantic), with the same Groq -> Gemini fallback."""
    _export_keys()
    s = get_settings()
    spec = {"main": s.llm_main, "fast": s.llm_fast, "judge": s.llm_judge, "verify": s.llm_verify}[role]
    # qwen on Groq emits malformed tool calls; JSON-schema mode is reliable (and ~6x faster than gpt-oss here)
    method = "json_schema" if "qwen" in spec else "function_calling"
    primary = _make(spec, temperature, _REASONING[role]).with_structured_output(schema, method=method)
    if role == "judge":
        return primary
    return primary.with_fallbacks([_make(s.llm_fallback, temperature).with_structured_output(schema)])
