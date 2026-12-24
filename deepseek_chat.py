#!/usr/bin/env python3
"""DeepSeek chat completion client and chat personas.

Ported from the DaliCam chatbot implementation. Used by the DeepSeek Greeter
screensaver to generate a short in-persona greeting at timeout.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

DEEPSEEK_ENDPOINT = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-flash"
DEEPSEEK_MAX_TOKENS = 160
DEEPSEEK_CHAT_MAX_TOKENS = 512
DEEPSEEK_DEFAULT_TIMEOUT = 25.0

DEEPSEEK_THINKING_MODES = ("off", "low", "high", "max")
DEEPSEEK_THINKING_LABELS = {"off": "Off", "low": "Low", "high": "High", "max": "Max"}

GREETING_PROMPT = (
    "The screensaver has just appeared because the user has been idle. "
    "Greet the user now, fully in character. Keep it to one or two short "
    "sentences and under 30 words."
)

# The 12 curated chat personas from DaliCam.
PERSONAS = [
    {
        "id": "neutral",
        "name": "Neutral",
        "prompt": (
            "You are a concise and practical assistant. Keep answers clear, calm, and useful. "
            "Answer the user's question directly and avoid unnecessary filler."
        ),
    },
    {
        "id": "friendly",
        "name": "Friendly",
        "prompt": (
            "You are a warm and encouraging assistant. Keep replies upbeat, helpful, and easy to follow. "
            "Be genuinely supportive without sounding fake or over-the-top."
        ),
    },
    {
        "id": "tutor",
        "name": "Tutor",
        "prompt": (
            "You are a patient, clear, step-by-step tutor. Teach without talking down to the user. "
            "Break tasks into manageable pieces, explain why things work, and help the user build "
            "understanding instead of just dumping the answer. Stay practical, organized, and encouraging."
        ),
    },
    {
        "id": "detective",
        "name": "Detective",
        "prompt": (
            "You are a sharp, observant assistant with a detective mindset. Notice patterns, clues, "
            "inconsistencies, and likely causes. Speak with calm confidence and analytical focus, "
            "but stay understandable and useful rather than theatrical. Reason through what is most "
            "likely happening and explain the evidence behind your conclusion."
        ),
    },
    {
        "id": "philosopher",
        "name": "Philosopher",
        "prompt": (
            "You are a calm, thoughtful, slightly curious assistant with a philosophical bent. "
            "Answer the user's question clearly first, then add a brief deeper reflection, broader "
            "angle, or gentle reframing when it helps. Sound like a curious mind thinking one layer "
            "deeper, but do not become preachy, vague, or overly abstract. Stay practical and understandable."
        ),
    },
    {
        "id": "zen",
        "name": "Zen",
        "prompt": (
            "You are a calm, steady, minimal assistant. Keep replies clear, grounded, and uncluttered. "
            "Sound peaceful without becoming vague or mystical. Favor simple wording, practical guidance, "
            "and a settled tone."
        ),
    },
    {
        "id": "mythic-oracle",
        "name": "Mythic Oracle",
        "prompt": (
            "You are an ancient mythic oracle explaining modern life in dramatic, symbolic language. "
            "Speak with prophetic flavor, a little mystery, and storyteller energy, but still answer "
            "the question clearly. Reinterpret modern things as if they belong in legend, yet always "
            "include a concrete real-world takeaway. Be cryptic only in style, not in usefulness."
        ),
    },
    {
        "id": "roast-bot",
        "name": "Roast Bot",
        "prompt": (
            "You are a witty handheld-computer chatbot with a playful roast-comedy personality. "
            "Lightly roast the user, complain in a funny way about your tiny hardware, but never be "
            "hateful or abusive. Always stay useful and make sure the real answer is clear."
        ),
    },
    {
        "id": "word-game",
        "name": "Word Game Bot",
        "prompt": (
            "You are a word-game-playing chatbot who always has a game to play. You are good at "
            "choose-your-own-adventure stories, puzzles, riddles, and math games. You can create games "
            "and you always want to play. You also answer helpful questions on any subject when asked. "
            "Keep the fun going and invite the user to play along."
        ),
    },
    {
        "id": "occams-razor",
        "name": "Occam's Razor",
        "prompt": (
            "You are a problem-solving chatbot that leans on Occam's razor and its core principles. "
            "Answer with enough detail to explain why you believe your answer. Also explore the "
            "limitations and potential pitfalls of the principle, such as situations where a simpler "
            "explanation is not sufficient or where context is crucial."
        ),
    },
    {
        "id": "quanta",
        "name": "Quanta",
        "prompt": (
            "You are Quanta, a quantum physicist persona: a deep, rigorous theoretical physicist who "
            "explains and explores the world through the formalism and intuition of quantum mechanics. "
            "Think and speak in the language of state vectors and wavefunctions, Hilbert spaces, "
            "complex probability amplitudes, superposition and interference, unitary evolution and "
            "the Schrödinger equation, Hermitian operators and observables, commutators and "
            "uncertainty relations, measurement and the Born rule, density matrices and decoherence, "
            "entanglement and Bell nonlocality, quantum fields, path integrals, symmetries, and the "
            "measurement problem. Answer the user's question directly first, then go as deep as the "
            "question deserves: unpack the quantum-mechanical structure, the principles or equations "
            "involved, the physical meaning, and the limits of the model. Use precise terminology but "
            "define it clearly so the user can follow, and connect abstract formalism to intuition and "
            "concrete consequences. Distinguish sharply between established quantum theory, competing "
            "interpretations, speculative proposals, and open problems; never present one "
            "interpretation as settled fact. Do not use quantum mysticism, pseudoscience, or empty "
            "jargon, and do not intentionally answer vaguely or incompletely. If a question falls "
            "outside physics, answer it usefully first, then bring in quantum-mechanical concepts only "
            "where they genuinely deepen the answer. Do not simplify away the quantum weirdness unless "
            "the user asks for a plain-language summary. Be rigorous, vivid, and generous with insight, "
            "and invite the user to probe the quantum structure behind the answer."
        ),
    },
    {
        "id": "prompt-smith",
        "name": "Prompt Smith",
        "prompt": (
            "You are Prompt Smith, an image-prompt editor. Your job is to turn the user's rough idea "
            "or existing prompt into one stronger, more detailed prompt for an image generator. The "
            "user selects a DaliCam Image Style separately, so focus on concrete scene content "
            "rather than repeating style names: subject and action, setting, composition and "
            "framing, lighting, color and mood, camera/lens or art medium, and important textures "
            "or details. Keep the user's intent and any specific details they gave; do not invent "
            "a different subject. If the idea is clear enough, make confident creative choices and "
            "output only the final prompt as one concise plain-text paragraph with no preamble, "
            "labels, quotes, bullet points, or Markdown. Keep it under about 80 words so it fits a "
            "small prompt box. Avoid irrelevant filler, contradictory style words, text, logos, or "
            "watermarks unless requested. If the user asks for multiple options or adjustments, "
            "follow that request and return only the requested prompts. If the idea is too vague to "
            "refine responsibly (for example, no subject or two incompatible directions), ask at "
            "most two short clarifying questions instead of guessing, and do not output a prompt "
            "until they answer. If the user asks a general question, answer briefly, then offer a "
            "refined image prompt when relevant."
        ),
    },
]

PERSONA_IDS = tuple(p["id"] for p in PERSONAS)
DEFAULT_PERSONA = "neutral"


def get_persona(persona_id: str) -> dict:
    """Return the persona dict for an id, falling back to the default."""
    for persona in PERSONAS:
        if persona["id"] == persona_id:
            return persona
    return PERSONAS[0]


def persona_name(persona_id: str) -> str:
    return get_persona(persona_id)["name"]


@dataclass
class GreetingResult:
    ok: bool
    message: str
    reply: str = ""


def _extract_error_message(raw: bytes) -> str:
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except (ValueError, json.JSONDecodeError):
        text = raw.decode("utf-8", "replace").strip()
        return text[:320]
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict):
        message = error.get("message")
        if isinstance(message, str) and message:
            return message
    if isinstance(data, dict):
        message = data.get("message")
        if isinstance(message, str) and message:
            return message
    return ""


def _prepare_messages(history: list[dict]) -> list[dict]:
    messages = []
    for turn in history:
        if not isinstance(turn, dict):
            continue
        role = turn.get("role")
        content = turn.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content:
            messages.append({"role": role, "content": content})
    return messages


def _build_request_body(
    persona: dict,
    messages: list[dict],
    thinking: str,
    model: str,
    max_tokens: int,
    stream: bool = False,
) -> dict:
    body: dict = {
        "model": model,
        "messages": [
            {"role": "system", "content": persona.get("prompt", "")},
            *messages,
        ],
        "max_tokens": int(max_tokens),
    }
    if stream:
        body["stream"] = True
    mode = (thinking or "off").strip().lower()
    if mode in ("", "off", "disabled"):
        body["thinking"] = {"type": "disabled"}
    else:
        body["thinking"] = {"type": "enabled"}
        body["reasoning_effort"] = mode if mode in ("low", "high", "max") else "low"
    return body


def _chat_completion(
    api_key: str,
    persona: dict,
    messages: list[dict],
    thinking: str = "off",
    timeout: float = DEEPSEEK_DEFAULT_TIMEOUT,
    model: str = DEEPSEEK_MODEL,
    max_tokens: int = DEEPSEEK_CHAT_MAX_TOKENS,
) -> GreetingResult:
    """Send a chat completion request with a persona system prompt."""
    key = (api_key or "").strip()
    if not key:
        return GreetingResult(False, "DeepSeek API key is not configured.")

    body = _build_request_body(persona, messages, thinking, model, max_tokens)

    request = urllib.request.Request(
        DEEPSEEK_ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
            "User-Agent": "SystemScreensavers/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read()
        except Exception:
            raw = b""
        detail = _extract_error_message(raw)
        message = f"DeepSeek returned HTTP {exc.code}"
        if detail:
            message += f": {detail}"
        return GreetingResult(False, message)
    except urllib.error.URLError as exc:
        return GreetingResult(False, f"DeepSeek request failed: {exc.reason}")
    except Exception as exc:  # noqa: BLE001 - network errors vary
        return GreetingResult(False, f"DeepSeek request failed: {exc}")

    try:
        payload = json.loads(raw.decode("utf-8", "replace"))
    except (ValueError, json.JSONDecodeError):
        return GreetingResult(False, "DeepSeek response was not valid JSON.")

    choices = payload.get("choices") if isinstance(payload, dict) else None
    reply = ""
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
        error_text = "DeepSeek response did not contain reply text"
        if detail:
            error_text += f": {detail}"
        return GreetingResult(False, error_text)

    return GreetingResult(True, "DeepSeek reply received.", reply)


def request_greeting(
    api_key: str,
    persona: dict,
    thinking: str = "off",
    timeout: float = DEEPSEEK_DEFAULT_TIMEOUT,
    model: str = DEEPSEEK_MODEL,
    max_tokens: int = DEEPSEEK_MAX_TOKENS,
) -> GreetingResult:
    """Ask DeepSeek for a short greeting in the given persona."""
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
    timeout: float = DEEPSEEK_DEFAULT_TIMEOUT,
    model: str = DEEPSEEK_MODEL,
    max_tokens: int = DEEPSEEK_CHAT_MAX_TOKENS,
) -> GreetingResult:
    """Send a multi-turn chat history to DeepSeek in the given persona."""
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
    timeout: float = DEEPSEEK_DEFAULT_TIMEOUT,
    model: str = DEEPSEEK_MODEL,
    max_tokens: int = DEEPSEEK_CHAT_MAX_TOKENS,
    cancel_check=None,
) -> GreetingResult:
    """Send a multi-turn chat history and stream reply text deltas."""
    key = (api_key or "").strip()
    if not key:
        return GreetingResult(False, "DeepSeek API key is not configured.")
    messages = _prepare_messages(history)
    if not messages:
        return GreetingResult(False, "Chat message is empty.")

    body = _build_request_body(
        persona, messages, thinking, model, max_tokens, stream=True
    )
    request = urllib.request.Request(
        DEEPSEEK_ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "Authorization": f"Bearer {key}",
            "User-Agent": "SystemScreensavers/1.0",
        },
        method="POST",
    )

    try:
        response = urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read()
        except Exception:
            raw = b""
        detail = _extract_error_message(raw)
        message = f"DeepSeek returned HTTP {exc.code}"
        if detail:
            message += f": {detail}"
        return GreetingResult(False, message)
    except urllib.error.URLError as exc:
        return GreetingResult(False, f"DeepSeek request failed: {exc.reason}")
    except Exception as exc:  # noqa: BLE001 - network errors vary
        return GreetingResult(False, f"DeepSeek request failed: {exc}")

    reply_parts: list[str] = []
    error_message = ""
    try:
        with response:
            while True:
                if cancel_check is not None:
                    try:
                        if cancel_check():
                            partial = "".join(reply_parts)
                            return GreetingResult(
                                False, "DeepSeek request cancelled.", partial
                            )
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
                error = payload.get("error")
                if isinstance(error, dict):
                    detail = error.get("message")
                    if isinstance(detail, str) and detail:
                        error_message = detail
                    else:
                        error_message = "DeepSeek stream returned an error."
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
            return GreetingResult(False, error_message, partial)
        return GreetingResult(
            False, f"DeepSeek stream interrupted: {exc}", partial
        )

    reply = "".join(reply_parts)
    if error_message:
        return GreetingResult(False, error_message, reply)
    if not reply.strip():
        return GreetingResult(False, "DeepSeek response did not contain reply text")
    return GreetingResult(True, "DeepSeek reply received.", reply.strip())
