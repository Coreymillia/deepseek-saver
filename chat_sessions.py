#!/usr/bin/env python3
"""Persistent session storage for the DeepSeek Chat screensaver."""

from __future__ import annotations

import json
import os
import time
import uuid

import config as appconfig

MAX_SESSIONS = 25


def _empty_usage() -> dict:
    return {"input": 0, "output": 0, "cache_read": 0, "total": 0}


def _sanitize_usage(raw) -> dict:
    usage = _empty_usage()
    if not isinstance(raw, dict):
        return usage
    for key in ("input", "output", "cache_read", "total"):
        try:
            usage[key] = max(0, int(raw.get(key, 0) or 0))
        except (TypeError, ValueError):
            usage[key] = 0
    return usage


def load_store(path=None) -> dict:
    """Load saved chat sessions, returning an empty store on any problem."""
    store = {"active_id": None, "sessions": []}
    path = path or appconfig.DEEPSEEK_CHAT_SESSIONS_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return store
    if not isinstance(data, dict):
        return store

    sessions = []
    raw_sessions = data.get("sessions")
    if isinstance(raw_sessions, list):
        for item in raw_sessions:
            if not isinstance(item, dict):
                continue
            session_id = item.get("id")
            if not isinstance(session_id, str) or not session_id:
                continue
            created = item.get("created")
            if not isinstance(created, (int, float)):
                created = time.time()
            updated = item.get("updated")
            if not isinstance(updated, (int, float)):
                updated = created
            persona = item.get("persona")
            if not isinstance(persona, str):
                persona = ""
            messages = []
            raw_messages = item.get("messages")
            if isinstance(raw_messages, list):
                for msg in raw_messages:
                    if (
                        isinstance(msg, dict)
                        and msg.get("role") in ("user", "assistant")
                        and isinstance(msg.get("content"), str)
                        and msg.get("content")
                    ):
                        entry_msg = {"role": msg["role"], "content": msg["content"]}
                        if msg.get("hidden"):
                            entry_msg["hidden"] = True
                        for key in ("image_prompt", "image_file", "image_error"):
                            value = msg.get(key)
                            if isinstance(value, str) and value:
                                entry_msg[key] = value
                        messages.append(entry_msg)
            usage = _sanitize_usage(item.get("usage"))
            try:
                cost = max(0.0, float(item.get("cost", 0.0) or 0.0))
            except (TypeError, ValueError):
                cost = 0.0
            try:
                context_tokens = max(0, int(item.get("context_tokens", 0) or 0))
            except (TypeError, ValueError):
                context_tokens = 0
            sessions.append(
                {
                    "id": session_id,
                    "created": float(created),
                    "updated": float(updated),
                    "persona": persona,
                    "messages": messages,
                    "usage": usage,
                    "cost": cost,
                    "context_tokens": context_tokens,
                }
            )

    sessions.sort(key=lambda s: s.get("updated", 0), reverse=True)
    sessions = sessions[:MAX_SESSIONS]
    store["sessions"] = sessions

    active_id = data.get("active_id")
    if isinstance(active_id, str) and any(s["id"] == active_id for s in sessions):
        store["active_id"] = active_id
    elif sessions:
        store["active_id"] = sessions[0]["id"]
    return store


def save_store(store: dict, path=None) -> None:
    """Persist sessions atomically, keeping the list bounded."""
    try:
        appconfig.ensure_state_dir()
        sessions = store.get("sessions")
        if not isinstance(sessions, list):
            sessions = []
        sessions.sort(key=lambda s: s.get("updated", 0), reverse=True)
        if len(sessions) > MAX_SESSIONS:
            sessions = sessions[:MAX_SESSIONS]
        store["sessions"] = sessions

        active_id = store.get("active_id")
        if active_id and not any(s.get("id") == active_id for s in sessions):
            store["active_id"] = sessions[0]["id"] if sessions else None

        path = path or appconfig.DEEPSEEK_CHAT_SESSIONS_PATH
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(store, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(path)
    except OSError:
        pass


def create_session(store: dict, persona_id: str = "", path=None) -> dict:
    """Create a fresh active session and persist it."""
    now = time.time()
    session_id = f"{int(now * 1000)}-{uuid.uuid4().hex[:6]}"
    session = {
        "id": session_id,
        "created": now,
        "updated": now,
        "persona": persona_id,
        "messages": [],
        "usage": _empty_usage(),
        "cost": 0.0,
        "context_tokens": 0,
    }
    sessions = store.setdefault("sessions", [])
    sessions.insert(0, session)
    store["active_id"] = session_id
    save_store(store, path)
    return session


def set_active(store: dict, session_id: str, path=None) -> dict | None:
    """Make a saved session active and return it, or None if missing."""
    for session in store.get("sessions", []):
        if session.get("id") == session_id:
            store["active_id"] = session_id
            save_store(store, path)
            return session
    return None


def session_title(session: dict) -> str:
    """Human-readable one-line title derived from session messages."""
    messages = session.get("messages", [])
    for role in ("user", "assistant"):
        for msg in messages:
            if msg.get("role") != role or msg.get("hidden"):
                continue
            text = " ".join(str(msg.get("content", "")).split())
            if not text:
                continue
            if len(text) > 44:
                return text[:41].rstrip() + "..."
            return text
    return "New chat"
