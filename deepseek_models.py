#!/usr/bin/env python3
"""DeepSeek model catalog, pricing, and token/cost helpers.

Pricing matches Pi's DeepSeek model catalog (USD per million tokens).
"""

from __future__ import annotations

DEEPSEEK_MODELS = (
    {
        "id": "deepseek-flash",
        "name": "DeepSeek Flash",
        "short": "FLASH",
        "context_window": 1_000_000,
        "max_output": 384_000,
        "pricing": {"input": 0.30, "output": 1.20, "cache_read": 0.006},
    },
    {
        "id": "deepseek-v4-pro",
        "name": "DeepSeek V4 Pro",
        "short": "V4 PRO",
        "context_window": 1_000_000,
        "max_output": 384_000,
        "pricing": {"input": 1.32, "output": 3.96, "cache_read": 0.044},
    },
)

DEFAULT_WORKSPACE_MODEL = "deepseek-flash"
MODEL_IDS = tuple(m["id"] for m in DEEPSEEK_MODELS)


def get_model(model_id: str) -> dict:
    for model in DEEPSEEK_MODELS:
        if model["id"] == model_id:
            return model
    return DEEPSEEK_MODELS[0]


def model_name(model_id: str) -> str:
    return get_model(model_id)["name"]


def model_short(model_id: str) -> str:
    return get_model(model_id)["short"]


def normalize_model_id(model_id) -> str:
    if isinstance(model_id, str):
        value = model_id.strip()
        if value in MODEL_IDS:
            return value
    return DEFAULT_WORKSPACE_MODEL


def normalize_usage(usage) -> dict:
    """Normalize an OpenAI/DeepSeek usage dict into token buckets."""
    if not isinstance(usage, dict):
        return {"input": 0, "output": 0, "cache_read": 0, "total": 0}
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    try:
        prompt = max(0, int(prompt or 0))
    except (TypeError, ValueError):
        prompt = 0
    try:
        completion = max(0, int(completion or 0))
    except (TypeError, ValueError):
        completion = 0

    cache_hit = usage.get("prompt_cache_hit_tokens")
    if not isinstance(cache_hit, (int, float)):
        details = usage.get("prompt_tokens_details")
        if isinstance(details, dict):
            cache_hit = details.get("cached_tokens")
    try:
        cache_read = max(0, int(cache_hit or 0))
    except (TypeError, ValueError):
        cache_read = 0
    cache_read = min(cache_read, prompt) if prompt else cache_read

    cache_miss = usage.get("prompt_cache_miss_tokens")
    if isinstance(cache_miss, (int, float)):
        try:
            input_tokens = max(0, int(cache_miss))
        except (TypeError, ValueError):
            input_tokens = max(0, prompt - cache_read)
    else:
        input_tokens = max(0, prompt - cache_read)

    total = usage.get("total_tokens")
    try:
        total = max(0, int(total or 0))
    except (TypeError, ValueError):
        total = 0
    if total <= 0:
        total = input_tokens + cache_read + completion

    return {
        "input": input_tokens,
        "output": completion,
        "cache_read": cache_read,
        "prompt": prompt,
        "total": total,
    }


def estimate_usage(system_prompt: str, history: list[dict], reply: str) -> dict:
    """Rough char/4 token estimate used when the API reports no usage."""
    prompt_chars = len(system_prompt or "")
    for turn in history:
        if isinstance(turn, dict):
            prompt_chars += len(str(turn.get("content", "")))
    prompt_tokens = max(1, (prompt_chars + 3) // 4)
    reply_tokens = max(0, (len(reply or "") + 3) // 4)
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": reply_tokens,
        "total_tokens": prompt_tokens + reply_tokens,
    }


def compute_cost(model_id: str, usage, off_peak: bool = False) -> float:
    model = get_model(model_id)
    tokens = normalize_usage(usage)
    pricing = model["pricing"]
    cost = (
        tokens["input"] * pricing["input"]
        + tokens["cache_read"] * pricing["cache_read"]
        + tokens["output"] * pricing["output"]
    ) / 1_000_000.0
    if off_peak:
        cost *= 0.5
    return cost


def format_tokens(value: float | int) -> str:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = 0
    if number >= 1_000_000:
        return f"{number / 1_000_000:.1f}M"
    if number >= 1_000:
        return f"{number / 1_000:.1f}k"
    return str(number)
