#!/usr/bin/env python3
"""Persistent session storage for the DeepSeek Chat screensaver."""

from __future__ import annotations

import json
import os
import time
import uuid

import config as appconfig

MAX_SESSIONS = 25


def load_store() -> dict:
    """Load saved chat sessions, returning an empty store on any problem."""
    store = {"active_id": None, "sessions": []}
    try:
        data = json.loads(appconfig.DEEPSEEK_CHAT_SESSIONS_PATH.read_text(encoding="utf-8"))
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
                        messages.append(
                            {"role": msg["role"], "content": msg["content"]}
                        )
            sessions.append(
                {
                    "id": session_id,
                    "created": float(created),
                    "updated": float(updated),
                    "persona": persona,
                    "messages": messages,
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


def save_store(store: dict) -> None:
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

        path = appconfig.DEEPSEEK_CHAT_SESSIONS_PATH
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(store, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(path)
    except OSError:
        pass


def create_session(store: dict, persona_id: str = "") -> dict:
    """Create a fresh active session and persist it."""
    now = time.time()
    session_id = f"{int(now * 1000)}-{uuid.uuid4().hex[:6]}"
    session = {
        "id": session_id,
        "created": now,
        "updated": now,
        "persona": persona_id,
        "messages": [],
    }
    sessions = store.setdefault("sessions", [])
    sessions.insert(0, session)
    store["active_id"] = session_id
    save_store(store)
    return session


def set_active(store: dict, session_id: str) -> dict | None:
    """Make a saved session active and return it, or None if missing."""
    for session in store.get("sessions", []):
        if session.get("id") == session_id:
            store["active_id"] = session_id
            save_store(store)
            return session
    return None


def session_title(session: dict) -> str:
    """Human-readable one-line title derived from session messages."""
    messages = session.get("messages", [])
    for role in ("user", "assistant"):
        for msg in messages:
            if msg.get("role") != role:
                continue
            text = " ".join(str(msg.get("content", "")).split())
            if not text:
                continue
            if len(text) > 44:
                return text[:41].rstrip() + "..."
            return text
    return "New chat"
