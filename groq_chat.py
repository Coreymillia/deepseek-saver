#!/usr/bin/env python3
"""Groq chat client for the chatbot Greeter, Persona Chat, and Adventure.

Uses Groq's OpenAI-compatible chat completions endpoint. Requests are capped to
Groq's free-tier budgets (10 RPM / 100 RPD / 8K TPM / 200K TPD) so the
chatbots do not accidentally consume paid-tier limits or trigger avoidable
rate-limit errors.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from deepseek_chat import (
    GREETING_PROMPT,
    GreetingResult,
    _extract_error_message,
    _prepare_messages,
)
from deepseek_models import normalize_usage

GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
GROQ_DEFAULT_TIMEOUT = 25.0

# Groq free-plan limits, shared by the free-tier chat models in the docs.
GROQ_FREE_RPM = 10
GROQ_FREE_RPD = 100
GROQ_FREE_TPM = 8_000
GROQ_FREE_TPD = 200_000

# Keep responses comfortably inside the 8K TPM budget. One request's prompt
# plus max completion tokens must fit in GROQ_FREE_TPM.
GROQ_MAX_COMPLETION_TOKENS = 1_024
GROQ_GREETING_MAX_TOKENS = 160
GROQ_TOKEN_SAFETY_MARGIN = 128

GROQ_MODELS = (
    {
        "id": "openai/gpt-oss-120b",
        "name": "GPT-OSS 120B",
        "short": "GPT-OSS 120B",
        # Effective limits used by this app after applying the free tier.
        "context_window": GROQ_FREE_TPM,
        "max_output": GROQ_MAX_COMPLETION_TOKENS,
        # Upstream model capabilities, before the free-tier cap.
        "model_context_window": 131_072,
        "model_max_output": 65_536,
        "free_rpm": GROQ_FREE_RPM,
        "free_rpd": GROQ_FREE_RPD,
        "free_tpm": GROQ_FREE_TPM,
        "free_tpd": GROQ_FREE_TPD,
    },
    {
        "id": "openai/gpt-oss-20b",
        "name": "GPT-OSS 20B",
        "short": "GPT-OSS 20B",
        "context_window": GROQ_FREE_TPM,
        "max_output": GROQ_MAX_COMPLETION_TOKENS,
        "model_context_window": 131_072,
        "model_max_output": 65_536,
        "free_rpm": GROQ_FREE_RPM,
        "free_rpd": GROQ_FREE_RPD,
        "free_tpm": GROQ_FREE_TPM,
        "free_tpd": GROQ_FREE_TPD,
    },
    {
        "id": "qwen/qwen3.8-27b",
        "name": "Qwen 3.8 27B",
        "short": "QWEN 3.8 27B",
        "context_window": GROQ_FREE_TPM,
        "max_output": GROQ_MAX_COMPLETION_TOKENS,
        "model_context_window": 131_072,
        "model_max_output": 16_384,
        "free_rpm": GROQ_FREE_RPM,
        "free_rpd": GROQ_FREE_RPD,
        "free_tpm": GROQ_FREE_TPM,
        "free_tpd": GROQ_FREE_TPD,
    },
)

# Highest-capacity free-tier model on Groq's list (GPT-OSS 120B).
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
GROQ_MODEL_IDS = tuple(model["id"] for model in GROQ_MODELS)


def get_groq_model(model_id: str) -> dict:
    for model in GROQ_MODELS:
        if model["id"] == model_id:
            return model
    return GROQ_MODELS[0]


def groq_model_name(model_id: str) -> str:
    return get_groq_model(model_id)["name"]


def normalize_groq_model(model_id) -> str:
    if isinstance(model_id, str):
        value = model_id.strip()
        if value in GROQ_MODEL_IDS:
            return value
    return DEFAULT_GROQ_MODEL


def _estimate_text_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def _estimate_message_tokens(message: dict) -> int:
    content = message.get("content")
    if not isinstance(content, str):
        content = str(content or "")
    return _estimate_text_tokens(content) + 4


def _estimate_messages_tokens(messages: list[dict]) -> int:
    return sum(_estimate_message_tokens(message) for message in messages)


def _finalize_messages(
    persona: dict, messages: list[dict], model_id: str
) -> list[dict]:
    """Build Groq messages; GPT-OSS prefers instructions in the user turn."""
    prompt = persona.get("prompt", "") if isinstance(persona, dict) else ""
    if not isinstance(prompt, str):
        prompt = ""
    prompt = prompt.strip()
    prepared = [
        {
            "role": message.get("role", "user"),
            "content": message.get("content", ""),
        }
        for message in messages
        if isinstance(message, dict)
        and message.get("role") in ("user", "assistant", "system")
    ]

    if model_id.startswith("openai/gpt-oss"):
        system_parts = [
            m["content"]
            for m in prepared
            if m.get("role") == "system"
            and isinstance(m.get("content"), str)
            and m["content"].strip()
        ]
        prepared = [m for m in prepared if m.get("role") != "system"]
        if prompt or system_parts:
            combined = "\n\n".join(part for part in [prompt, *system_parts] if part)
            target_index = None
            for index in range(len(prepared) - 1, -1, -1):
                if prepared[index].get("role") == "user":
                    target_index = index
                    break
            if target_index is None:
                prepared.append({"role": "user", "content": combined})
            else:
                existing = prepared[target_index].get("content", "")
                if not isinstance(existing, str):
                    existing = str(existing)
                prepared[target_index]["content"] = (
                    f"{combined}\n\n{existing}" if existing else combined
                )
        return prepared

    result = []
    if prompt:
        result.append({"role": "system", "content": prompt})
    result.extend(prepared)
    return result


def _trim_messages(
    persona: dict,
    history: list[dict],
    model_id: str,
    prompt_budget: int,
) -> list[dict]:
    """Drop oldest history and finally truncate if needed to fit the budget."""
    prepared = _prepare_messages(history)
    if not prepared:
        return []
    # Drop oldest turns first; never leave an assistant message at the front.
    while len(prepared) > 1:
        messages = _finalize_messages(persona, prepared, model_id)
        if _estimate_messages_tokens(messages) <= prompt_budget:
            return messages
        prepared.pop(0)
        while len(prepared) > 1 and prepared[0].get("role") != "user":
            prepared.pop(0)

    messages = _finalize_messages(persona, prepared, model_id)
    # If a single very large message still exceeds the budget, shorten it.
    guard = 0
    while messages and _estimate_messages_tokens(messages) > prompt_budget and guard < 80:
        guard += 1
        index = max(
            range(len(messages)),
            key=lambda i: len(str(messages[i].get("content", ""))),
        )
        content = str(messages[index].get("content", ""))
        if len(content) <= 16:
            break
        overflow = _estimate_messages_tokens(messages) - prompt_budget
        new_length = max(16, len(content) - max(16, overflow * 4 + 8))
        if new_length >= len(content):
            break
        messages[index]["content"] = content[:new_length].rstrip() + "…"
    return messages


def _reasoning_effort(model_id: str, thinking: str) -> str:
    mode = (thinking or "off").strip().lower()
    if model_id.startswith("qwen/"):
        return {
            "off": "none",
            "low": "low",
            "high": "high",
            "max": "high",
        }.get(mode, "none")
    # GPT-OSS supports low/medium/high, with low as the cheapest option.
    return {
        "off": "low",
        "low": "low",
        "high": "high",
        "max": "high",
    }.get(mode, "low")


def _prepare_groq_request(
    persona: dict,
    history: list[dict],
    thinking: str,
    model_id: str,
    max_tokens: int,
    stream: bool,
) -> tuple[dict, int, int]:
    model = get_groq_model(model_id)
    max_completion = max(
        1, min(int(max_tokens), int(model["max_output"]), GROQ_MAX_COMPLETION_TOKENS)
    )
    prompt_budget = max(
        256, GROQ_FREE_TPM - max_completion - GROQ_TOKEN_SAFETY_MARGIN
    )
    messages = _trim_messages(persona, history, model["id"], prompt_budget)
    prompt_tokens = _estimate_messages_tokens(messages)
    # Guard against rounding/overhead pushing a request over the TPM budget.
    available = GROQ_FREE_TPM - prompt_tokens - GROQ_TOKEN_SAFETY_MARGIN
    if available >= 32 and max_completion > available:
        max_completion = max(32, available)
    body: dict = {
        "model": model["id"],
        "messages": messages,
        "max_completion_tokens": int(max_completion),
        "reasoning_effort": _reasoning_effort(model["id"], thinking),
        "reasoning_format": "hidden",
    }
    if stream:
        body["stream"] = True
        body["stream_options"] = {"include_usage": True}
    return body, prompt_tokens, max_completion


# ---------------------------------------------------------------------------
# Free-tier budget tracking
# ---------------------------------------------------------------------------

def _default_usage_path() -> Path:
    state_home = os.environ.get("XDG_STATE_HOME")
    if state_home:
        base = Path(state_home)
    else:
        base = Path.home() / ".local" / "state"
    return base / "system-screensaver" / "groq_free_usage.json"


class _GroqFreeLimiter:
    """Client-side approximation of Groq's free-tier request/token budgets."""

    def __init__(self) -> None:
        self._usage_path = _default_usage_path()
        self._lock = threading.Lock()
        self._events: list[tuple[float, int]] = []
        self._day = date.today().isoformat()
        self._requests = 0
        self._tokens = 0
        self._load()

    def _load(self) -> None:
        try:
            data = json.loads(self._usage_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        if data.get("date") != self._day:
            return
        try:
            self._requests = max(0, int(data.get("requests", 0) or 0))
            self._tokens = max(0, int(data.get("tokens", 0) or 0))
        except (TypeError, ValueError):
            self._requests = 0
            self._tokens = 0

    def _save_locked(self) -> None:
        try:
            self._usage_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "date": self._day,
                "requests": int(self._requests),
                "tokens": int(self._tokens),
            }
            tmp = self._usage_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(payload) + "\n", encoding="utf-8")
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            tmp.replace(self._usage_path)
        except OSError:
            pass

    def _refresh_day_locked(self) -> None:
        today = date.today().isoformat()
        if today != self._day:
            self._day = today
            self._requests = 0
            self._tokens = 0
            self._save_locked()

    def _prune_locked(self, now: float) -> None:
        self._events = [
            (stamp, tokens)
            for stamp, tokens in self._events
            if now - stamp < 60.0
        ]

    def reserve(
        self, prompt_tokens: int, max_completion_tokens: int, cancel_check=None
    ) -> tuple[bool, str]:
        needed = max(1, int(prompt_tokens) + int(max_completion_tokens))
        if needed > GROQ_FREE_TPM:
            return (
                False,
                f"Groq free-tier per-minute token limit is {GROQ_FREE_TPM:,} tokens.",
            )
        while True:
            with self._lock:
                self._refresh_day_locked()
                if self._requests + 1 > GROQ_FREE_RPD:
                    return (
                        False,
                        f"Groq free-tier daily limit reached ({GROQ_FREE_RPD} requests/day). "
                        "Try again tomorrow.",
                    )
                if self._tokens + needed > GROQ_FREE_TPD:
                    return (
                        False,
                        f"Groq free-tier daily token limit reached "
                        f"({GROQ_FREE_TPD:,} tokens/day). Try again tomorrow.",
                    )
                now = time.monotonic()
                self._prune_locked(now)
                used = sum(tokens for _stamp, tokens in self._events)
                if (
                    len(self._events) < GROQ_FREE_RPM
                    and used + needed <= GROQ_FREE_TPM
                ):
                    return True, ""
                if len(self._events) >= GROQ_FREE_RPM:
                    wait = max(0.05, 60.0 - (now - self._events[0][0]) + 0.05)
                else:
                    excess = used + needed - GROQ_FREE_TPM
                    acc = 0
                    wait = 60.0
                    for stamp, tokens in self._events:
                        acc += tokens
                        if acc >= excess:
                            wait = max(0.05, 60.0 - (now - stamp) + 0.05)
                            break
            if cancel_check is not None:
                try:
                    if cancel_check():
                        return False, "Groq request cancelled."
                except Exception:
                    pass
            time.sleep(min(max(wait, 0.05), 0.5))

    def record(self, tokens: int) -> None:
        with self._lock:
            self._refresh_day_locked()
            token_count = max(0, int(tokens or 0))
            self._requests += 1
            self._tokens += token_count
            now = time.monotonic()
            self._events.append((now, token_count))
            self._prune_locked(now)
            self._save_locked()


_limiter: _GroqFreeLimiter | None = None
_limiter_lock = threading.Lock()


def _get_limiter() -> _GroqFreeLimiter:
    global _limiter
    with _limiter_lock:
        if _limiter is None:
            _limiter = _GroqFreeLimiter()
        return _limiter


def _record_result(result: GreetingResult, prompt_tokens: int) -> None:
    usage = result.usage if isinstance(result.usage, dict) else None
    if usage is not None:
        normalized = normalize_usage(usage)
        tokens = int(normalized.get("total", 0) or 0)
        if tokens <= 0:
            tokens = (
                int(normalized.get("prompt", 0) or 0)
                + int(normalized.get("output", 0) or 0)
            )
    else:
        tokens = int(prompt_tokens) + _estimate_text_tokens(result.reply or "")
    if tokens <= 0:
        tokens = int(prompt_tokens)
    _get_limiter().record(tokens)


# ---------------------------------------------------------------------------
# HTTP requests
# ---------------------------------------------------------------------------

def _build_headers(key: str, stream: bool = False) -> dict:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {key}",
        "User-Agent": "SystemScreensavers/1.0",
    }
    if stream:
        headers["Accept"] = "text/event-stream"
    return headers


def _http_error_message(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read()
    except Exception:
        raw = b""
    detail = _extract_error_message(raw)
    message = f"Groq returned HTTP {exc.code}"
    if detail:
        message += f": {detail}"
    return message


def _chat_completion(
    api_key: str,
    persona: dict,
    messages: list[dict],
    thinking: str = "off",
    timeout: float = GROQ_DEFAULT_TIMEOUT,
    model: str = DEFAULT_GROQ_MODEL,
    max_tokens: int = GROQ_MAX_COMPLETION_TOKENS,
) -> GreetingResult:
    key = (api_key or "").strip()
    if not key:
        return GreetingResult(False, "Groq API key is not configured.")
    if not messages:
        return GreetingResult(False, "Chat message is empty.")

    body, prompt_tokens, _max_completion = _prepare_groq_request(
        persona, messages, thinking, model, max_tokens, stream=False
    )
    ok, wait_error = _get_limiter().reserve(
        prompt_tokens, _max_completion
    )
    if not ok:
        return GreetingResult(False, wait_error)

    request = urllib.request.Request(
        GROQ_ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        headers=_build_headers(key, stream=False),
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        result = GreetingResult(False, _http_error_message(exc))
        _record_result(result, prompt_tokens)
        return result
    except urllib.error.URLError as exc:
        result = GreetingResult(False, f"Groq request failed: {exc.reason}")
        _record_result(result, prompt_tokens)
        return result
    except Exception as exc:  # noqa: BLE001 - network errors vary
        result = GreetingResult(False, f"Groq request failed: {exc}")
        _record_result(result, prompt_tokens)
        return result

    try:
        payload = json.loads(raw.decode("utf-8", "replace"))
    except (ValueError, json.JSONDecodeError):
        result = GreetingResult(False, "Groq response was not valid JSON.")
        _record_result(result, prompt_tokens)
        return result

    choices = payload.get("choices") if isinstance(payload, dict) else None
    reply = ""
    usage = payload.get("usage") if isinstance(payload, dict) else None
    if not isinstance(usage, dict):
        x_groq = payload.get("x_groq") if isinstance(payload, dict) else None
        usage = x_groq.get("usage") if isinstance(x_groq, dict) else None
    if not isinstance(usage, dict):
        usage = None
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, dict):
            message = first.get("message")
            if isinstance(message, dict):
                content = message.get("content")
                if isinstance(content, str):
                    reply = content.strip()
    if not reply:
        detail = _extract_error_message(raw)
        error_text = "Groq response did not contain reply text"
        if detail:
            error_text += f": {detail}"
        result = GreetingResult(False, error_text, usage=usage)
        _record_result(result, prompt_tokens)
        return result

    result = GreetingResult(True, "Groq reply received.", reply, usage=usage)
    _record_result(result, prompt_tokens)
    return result


def request_greeting(
    api_key: str,
    persona: dict,
    thinking: str = "off",
    timeout: float = GROQ_DEFAULT_TIMEOUT,
    model: str = DEFAULT_GROQ_MODEL,
    max_tokens: int = GROQ_GREETING_MAX_TOKENS,
) -> GreetingResult:
    """Ask Groq for a short greeting in the given persona."""
    return _chat_completion(
        api_key,
        persona,
        [{"role": "user", "content": GREETING_PROMPT}],
        thinking=thinking,
        timeout=timeout,
        model=model,
        max_tokens=max_tokens,
    )


def send_chat_request(
    api_key: str,
    persona: dict,
    history: list[dict],
    thinking: str = "off",
    timeout: float = GROQ_DEFAULT_TIMEOUT,
    model: str = DEFAULT_GROQ_MODEL,
    max_tokens: int = GROQ_MAX_COMPLETION_TOKENS,
) -> GreetingResult:
    """Send a multi-turn chat history to Groq in the given persona."""
    messages = _prepare_messages(history)
    if not messages:
        return GreetingResult(False, "Chat message is empty.")
    return _chat_completion(
        api_key,
        persona,
        messages,
        thinking=thinking,
        timeout=timeout,
        model=model,
        max_tokens=max_tokens,
    )


def stream_chat_request(
    api_key: str,
    persona: dict,
    history: list[dict],
    on_delta=None,
    thinking: str = "off",
    timeout: float = GROQ_DEFAULT_TIMEOUT,
    model: str = DEFAULT_GROQ_MODEL,
    max_tokens: int = GROQ_MAX_COMPLETION_TOKENS,
    cancel_check=None,
    tools: list[dict] | None = None,
) -> GreetingResult:
    """Send a multi-turn chat history and stream Groq reply text deltas.

    ``tools`` is accepted for signature compatibility with the DeepSeek client
    but Groq chat/adventure does not use agent tools.
    """
    key = (api_key or "").strip()
    if not key:
        return GreetingResult(False, "Groq API key is not configured.")
    messages = _prepare_messages(history)
    if not messages:
        return GreetingResult(False, "Chat message is empty.")

    body, prompt_tokens, max_completion = _prepare_groq_request(
        persona, history, thinking, model, max_tokens, stream=True
    )
    ok, wait_error = _get_limiter().reserve(
        prompt_tokens, max_completion, cancel_check=cancel_check
    )
    if not ok:
        return GreetingResult(False, wait_error)

    request = urllib.request.Request(
        GROQ_ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        headers=_build_headers(key, stream=True),
        method="POST",
    )
    try:
        response = urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        result = GreetingResult(False, _http_error_message(exc))
        _record_result(result, prompt_tokens)
        return result
    except urllib.error.URLError as exc:
        result = GreetingResult(False, f"Groq request failed: {exc.reason}")
        _record_result(result, prompt_tokens)
        return result
    except Exception as exc:  # noqa: BLE001 - network errors vary
        result = GreetingResult(False, f"Groq request failed: {exc}")
        _record_result(result, prompt_tokens)
        return result

    reply_parts: list[str] = []
    error_message = ""
    usage_data: dict | None = None
    try:
        with response:
            while True:
                if cancel_check is not None:
                    try:
                        if cancel_check():
                            partial = "".join(reply_parts)
                            result = GreetingResult(
                                False, "Groq request cancelled.", partial
                            )
                            _record_result(result, prompt_tokens)
                            return result
                    except Exception:
                        pass
                raw_line = response.readline()
                if not raw_line:
                    break
                line = raw_line.decode("utf-8", "replace").strip()
                if not line or line.startswith(":") or not line.startswith("data:"):
                    continue
                payload_text = line[5:].strip()
                if payload_text == "[DONE]":
                    break
                try:
                    payload = json.loads(payload_text)
                except (ValueError, json.JSONDecodeError):
                    continue
                if not isinstance(payload, dict):
                    continue
                usage = payload.get("usage")
                if not isinstance(usage, dict):
                    x_groq = payload.get("x_groq")
                    if isinstance(x_groq, dict):
                        usage = x_groq.get("usage")
                if isinstance(usage, dict):
                    usage_data = usage
                error = payload.get("error")
                if isinstance(error, dict):
                    detail = error.get("message")
                    if isinstance(detail, str) and detail:
                        error_message = detail
                    else:
                        error_message = "Groq stream returned an error."
                    break
                choices = payload.get("choices")
                if not isinstance(choices, list) or not choices:
                    continue
                first = choices[0]
                if not isinstance(first, dict):
                    continue
                delta = first.get("delta")
                if not isinstance(delta, dict):
                    continue
                content = delta.get("content")
                if isinstance(content, str) and content:
                    reply_parts.append(content)
                    if on_delta is not None:
                        try:
                            on_delta(content)
                        except Exception:
                            pass
    except Exception as exc:  # noqa: BLE001 - read errors vary
        partial = "".join(reply_parts)
        if error_message:
            result = GreetingResult(False, error_message, partial)
        else:
            result = GreetingResult(
                False, f"Groq stream interrupted: {exc}", partial
            )
        _record_result(result, prompt_tokens)
        return result

    reply = "".join(reply_parts)
    if error_message:
        result = GreetingResult(False, error_message, reply, usage=usage_data)
        _record_result(result, prompt_tokens)
        return result
    if not reply.strip():
        result = GreetingResult(
            False, "Groq response did not contain reply text", usage=usage_data
        )
        _record_result(result, prompt_tokens)
        return result
    result = GreetingResult(
        True,
        "Groq reply received.",
        reply.strip(),
        usage=usage_data,
    )
    _record_result(result, prompt_tokens)
    return result
