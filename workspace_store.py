#!/usr/bin/env python3
"""Persistent workspace/session/history store for the DeepSeek Workspace."""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path

import config as appconfig

MAX_RECENT_WORKSPACES = 10
MAX_HISTORY_ENTRIES = 200
MAX_MESSAGES = 400
MAX_SESSIONS_PER_WORKSPACE = 20


def normalize_workspace(path) -> str | None:
    """Expand and resolve a directory path, or return None if invalid."""
    if not isinstance(path, (str, os.PathLike)):
        return None
    text = str(path).strip()
    if not text:
        return None
    try:
        candidate = Path(text).expanduser()
        if not candidate.is_absolute():
            candidate = Path.cwd() / candidate
        resolved = candidate.resolve()
    except (OSError, RuntimeError):
        return None
    if not resolved.is_dir():
        return None
    return str(resolved)


def _empty_usage() -> dict:
    return {"input": 0, "output": 0, "cache_read": 0, "total": 0}


def _new_session_id(now: float | None = None) -> str:
    now = time.time() if now is None else now
    return f"{int(now * 1000)}-{uuid.uuid4().hex[:6]}"


def _default_session(now: float | None = None, session_id: str | None = None) -> dict:
    now = time.time() if now is None else now
    return {
        "id": session_id or _new_session_id(now),
        "created": now,
        "updated": now,
        "messages": [],
        "usage": _empty_usage(),
        "cost": 0.0,
        "context_tokens": 0,
        "code_confirmed": False,
    }


def _default_entry() -> dict:
    now = time.time()
    session = _default_session(now)
    return {
        "active_session_id": session["id"],
        "sessions": [session],
        "history": [],
        "mode": "agent",
        "updated": now,
    }


def _sanitize_messages(raw) -> list[dict]:
    messages = []
    if not isinstance(raw, list):
        return messages
    valid_roles = {
        "user",
        "assistant",
        "shell",
        "output",
        "error",
        "system",
        "tool",
    }
    for msg in raw:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role")
        content = msg.get("content")
        if role not in valid_roles or not isinstance(content, str):
            continue
        item: dict = {"role": role, "content": content}
        if role == "assistant":
            clean_calls = []
            raw_calls = msg.get("tool_calls")
            if isinstance(raw_calls, list):
                for call in raw_calls:
                    if not isinstance(call, dict):
                        continue
                    function = call.get("function")
                    if not isinstance(function, dict):
                        continue
                    name = function.get("name")
                    if not isinstance(name, str) or not name:
                        continue
                    arguments = function.get("arguments", "{}")
                    if not isinstance(arguments, str):
                        arguments = json.dumps(arguments)
                    clean_calls.append(
                        {
                            "id": str(call.get("id", "") or ""),
                            "type": call.get("type", "function")
                            if isinstance(call.get("type"), str)
                            else "function",
                            "function": {"name": name, "arguments": arguments},
                        }
                    )
            if clean_calls:
                item["tool_calls"] = clean_calls
            if not content and not clean_calls:
                continue
        elif role == "tool":
            tool_call_id = msg.get("tool_call_id")
            if not isinstance(tool_call_id, str) or not tool_call_id:
                continue
            item["tool_call_id"] = tool_call_id
            name = msg.get("name")
            if isinstance(name, str):
                item["name"] = name
            write_diff = msg.get("write_diff")
            if isinstance(write_diff, list):
                clean_diff = []
                for entry in write_diff:
                    if not isinstance(entry, dict):
                        continue
                    text = entry.get("text")
                    kind = entry.get("kind")
                    if (
                        isinstance(text, str)
                        and kind in ("add", "del", "ctx", "hunk")
                    ):
                        clean_diff.append(
                            {"text": text[:2000], "kind": kind}
                        )
                if clean_diff:
                    item["write_diff"] = clean_diff[:100]
            if not content:
                item["content"] = "(empty result)"
        elif not content:
            continue
        messages.append(item)
    return messages[-MAX_MESSAGES:]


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


def _sanitize_session(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    session_id = raw.get("id")
    if not isinstance(session_id, str) or not session_id:
        session_id = _new_session_id()
    created = raw.get("created")
    if not isinstance(created, (int, float)):
        created = time.time()
    updated = raw.get("updated")
    if not isinstance(updated, (int, float)):
        updated = created
    try:
        cost = max(0.0, float(raw.get("cost", 0.0) or 0.0))
    except (TypeError, ValueError):
        cost = 0.0
    try:
        context_tokens = max(0, int(raw.get("context_tokens", 0) or 0))
    except (TypeError, ValueError):
        context_tokens = 0
    return {
        "id": session_id,
        "created": float(created),
        "updated": float(updated),
        "messages": _sanitize_messages(raw.get("messages")),
        "usage": _sanitize_usage(raw.get("usage")),
        "cost": cost,
        "context_tokens": context_tokens,
        "code_confirmed": bool(raw.get("code_confirmed", False)),
    }


def _sanitize_entry(raw) -> dict:
    if not isinstance(raw, dict):
        return _default_entry()

    history = []
    raw_history = raw.get("history")
    if isinstance(raw_history, list):
        for item in raw_history:
            if isinstance(item, str) and item:
                history.append(item)
    history = history[-MAX_HISTORY_ENTRIES:]
    mode = raw.get("mode")
    mode = mode if mode in ("agent", "shell") else "agent"

    sessions: list[dict] = []
    seen_ids: set[str] = set()
    raw_sessions = raw.get("sessions")
    if isinstance(raw_sessions, list):
        for raw_session in raw_sessions:
            session = _sanitize_session(raw_session)
            if session is None or session["id"] in seen_ids:
                continue
            seen_ids.add(session["id"])
            sessions.append(session)

    if not sessions:
        # Migrate the old single-transcript workspace entry into a session.
        legacy_has_data = any(
            key in raw
            for key in (
                "messages",
                "usage",
                "cost",
                "context_tokens",
                "code_confirmed",
            )
        )
        updated = raw.get("updated")
        if not isinstance(updated, (int, float)):
            updated = time.time()
        if legacy_has_data:
            legacy = _sanitize_session(
                {
                    "id": f"{int(updated * 1000)}-legacy",
                    "created": updated,
                    "updated": updated,
                    "messages": raw.get("messages"),
                    "usage": raw.get("usage"),
                    "cost": raw.get("cost", 0.0),
                    "context_tokens": raw.get("context_tokens", 0),
                    "code_confirmed": raw.get("code_confirmed", False),
                }
            )
            if legacy is not None:
                sessions.append(legacy)
        if not sessions:
            sessions.append(_default_session(updated))

    sessions.sort(key=lambda s: s.get("updated", 0), reverse=True)
    sessions = sessions[:MAX_SESSIONS_PER_WORKSPACE]

    active_id = raw.get("active_session_id")
    if not isinstance(active_id, str) or not any(
        s["id"] == active_id for s in sessions
    ):
        active_id = sessions[0]["id"]

    updated = raw.get("updated")
    if not isinstance(updated, (int, float)):
        updated = max(
            [s.get("updated", 0) for s in sessions] or [time.time()]
        )

    return {
        "active_session_id": active_id,
        "sessions": sessions,
        "history": history,
        "mode": mode,
        "updated": float(updated),
    }


def load_store() -> dict:
    store = {"last_workspace": "", "recent_workspaces": [], "workspaces": {}}
    try:
        data = json.loads(
            appconfig.DEEPSEEK_WORKSPACE_STATE_PATH.read_text(encoding="utf-8")
        )
    except (OSError, ValueError, json.JSONDecodeError):
        return store
    if not isinstance(data, dict):
        return store

    workspaces = {}
    raw_workspaces = data.get("workspaces")
    if isinstance(raw_workspaces, dict):
        for path, raw_entry in raw_workspaces.items():
            if isinstance(path, str) and path.startswith("/"):
                workspaces[path] = _sanitize_entry(raw_entry)
    store["workspaces"] = workspaces

    recent = []
    raw_recent = data.get("recent_workspaces")
    if isinstance(raw_recent, list):
        for item in raw_recent:
            if isinstance(item, str) and item.startswith("/") and item not in recent:
                recent.append(item)
    store["recent_workspaces"] = recent[:MAX_RECENT_WORKSPACES]

    last = data.get("last_workspace")
    if isinstance(last, str) and last in workspaces:
        store["last_workspace"] = last
    elif recent:
        store["last_workspace"] = recent[0]
    return store


def save_store(store: dict) -> None:
    try:
        appconfig.ensure_state_dir()
        workspaces = store.get("workspaces")
        if isinstance(workspaces, dict):
            for entry in workspaces.values():
                if not isinstance(entry, dict):
                    continue
                sessions = entry.get("sessions")
                if not isinstance(sessions, list) or not sessions:
                    session = _default_session()
                    entry["sessions"] = [session]
                    entry["active_session_id"] = session["id"]
                    sessions = entry["sessions"]
                for session in sessions:
                    if not isinstance(session, dict):
                        continue
                    messages = session.get("messages")
                    if (
                        isinstance(messages, list)
                        and len(messages) > MAX_MESSAGES
                    ):
                        session["messages"] = messages[-MAX_MESSAGES:]
                sessions.sort(key=lambda s: s.get("updated", 0), reverse=True)
                active_id = entry.get("active_session_id")
                if len(sessions) > MAX_SESSIONS_PER_WORKSPACE:
                    kept = sessions[:MAX_SESSIONS_PER_WORKSPACE]
                    if active_id and not any(
                        s.get("id") == active_id for s in kept
                    ):
                        active = next(
                            (
                                s
                                for s in sessions
                                if s.get("id") == active_id
                            ),
                            None,
                        )
                        if active is not None:
                            kept[-1] = active
                            kept.sort(
                                key=lambda s: s.get("updated", 0),
                                reverse=True,
                            )
                    sessions = kept
                entry["sessions"] = sessions
                if not isinstance(active_id, str) or not any(
                    s.get("id") == active_id for s in sessions
                ):
                    entry["active_session_id"] = sessions[0].get("id", "")
                history = entry.get("history")
                if (
                    isinstance(history, list)
                    and len(history) > MAX_HISTORY_ENTRIES
                ):
                    entry["history"] = history[-MAX_HISTORY_ENTRIES:]
                # Drop legacy single-session keys if present.
                for legacy_key in (
                    "messages",
                    "usage",
                    "cost",
                    "context_tokens",
                    "code_confirmed",
                ):
                    entry.pop(legacy_key, None)

        recent = store.get("recent_workspaces")
        if isinstance(recent, list):
            deduped = []
            for path in recent:
                if isinstance(path, str) and path and path not in deduped:
                    deduped.append(path)
            store["recent_workspaces"] = deduped[:MAX_RECENT_WORKSPACES]
        path = appconfig.DEEPSEEK_WORKSPACE_STATE_PATH
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(store, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(path)
    except OSError:
        pass


def get_entry(store: dict, workspace: str) -> dict:
    workspaces = store.setdefault("workspaces", {})
    entry = workspaces.get(workspace)
    if not isinstance(entry, dict):
        entry = _default_entry()
        workspaces[workspace] = entry
        return entry
    sessions = entry.get("sessions")
    if not isinstance(sessions, list) or not sessions:
        entry = _sanitize_entry(entry)
        workspaces[workspace] = entry
    active_id = entry.get("active_session_id")
    if not isinstance(active_id, str) or not any(
        isinstance(s, dict) and s.get("id") == active_id
        for s in entry.get("sessions", [])
    ):
        entry["active_session_id"] = entry["sessions"][0].get("id", "")
    return entry


def get_active_session(entry: dict) -> dict:
    sessions = entry.get("sessions") or []
    active_id = entry.get("active_session_id")
    for session in sessions:
        if isinstance(session, dict) and session.get("id") == active_id:
            return session
    if sessions and isinstance(sessions[0], dict):
        entry["active_session_id"] = sessions[0].get("id", "")
        return sessions[0]
    session = _default_session()
    entry["sessions"] = [session]
    entry["active_session_id"] = session["id"]
    return session


def set_active_workspace(store: dict, workspace: str) -> dict:
    entry = get_entry(store, workspace)
    get_active_session(entry)
    store["last_workspace"] = workspace
    recent = [p for p in store.get("recent_workspaces", []) if p != workspace]
    recent.insert(0, workspace)
    store["recent_workspaces"] = recent[:MAX_RECENT_WORKSPACES]
    save_store(store)
    return entry


def create_session(store: dict, workspace: str, mode: str | None = None) -> dict:
    entry = get_entry(store, workspace)
    now = time.time()
    session = _default_session(now)
    sessions = entry.setdefault("sessions", [])
    sessions.insert(0, session)
    entry["active_session_id"] = session["id"]
    entry["updated"] = now
    save_store(store)
    return session


def set_active_session(
    store: dict, workspace: str, session_id: str
) -> dict | None:
    entry = get_entry(store, workspace)
    for session in entry.get("sessions", []):
        if isinstance(session, dict) and session.get("id") == session_id:
            entry["active_session_id"] = session_id
            save_store(store)
            return session
    return None


def delete_session(store: dict, workspace: str, session_id: str) -> bool:
    entry = get_entry(store, workspace)
    sessions = entry.get("sessions", [])
    remaining = [
        s
        for s in sessions
        if not (isinstance(s, dict) and s.get("id") == session_id)
    ]
    if len(remaining) == len(sessions):
        return False
    if not remaining:
        remaining = [_default_session()]
    entry["sessions"] = remaining
    if entry.get("active_session_id") == session_id:
        entry["active_session_id"] = remaining[0]["id"]
    entry["updated"] = time.time()
    save_store(store)
    return True


def add_usage(
    store: dict,
    workspace: str,
    usage: dict,
    cost: float,
    context_tokens: int,
    session_id: str | None = None,
) -> None:
    entry = get_entry(store, workspace)
    session = None
    if session_id is not None:
        for candidate in entry.get("sessions", []):
            if isinstance(candidate, dict) and candidate.get("id") == session_id:
                session = candidate
                break
    if session is None:
        session = get_active_session(entry)
    totals = session.setdefault("usage", _empty_usage())
    for key in ("input", "output", "cache_read", "total"):
        try:
            totals[key] = max(0, int(totals.get(key, 0) or 0)) + max(
                0, int(usage.get(key, 0) or 0)
            )
        except (TypeError, ValueError):
            totals[key] = int(totals.get(key, 0) or 0)
    try:
        session["cost"] = max(
            0.0, float(session.get("cost", 0.0) or 0.0)
        ) + max(0.0, cost)
    except (TypeError, ValueError):
        session["cost"] = max(0.0, cost)
    session["context_tokens"] = max(0, int(context_tokens))
    session["updated"] = time.time()
    entry["updated"] = session["updated"]
    save_store(store)


def reset_session(store: dict, workspace: str) -> dict:
    """Reset the active session's transcript/usage in place."""
    entry = get_entry(store, workspace)
    session = get_active_session(entry)
    history_session_id = session.get("id")
    session.clear()
    session.update(_default_session(session_id=history_session_id))
    session["updated"] = time.time()
    entry["updated"] = session["updated"]
    save_store(store)
    return session


def append_history(store: dict, workspace: str, text: str) -> list[str]:
    entry = get_entry(store, workspace)
    history = entry.setdefault("history", [])
    if text and (not history or history[-1] != text):
        history.append(text)
        if len(history) > MAX_HISTORY_ENTRIES:
            del history[:-MAX_HISTORY_ENTRIES]
        entry["updated"] = time.time()
        save_store(store)
    return history


def session_title(session: dict) -> str:
    """Human-readable title derived from the first meaningful session message."""
    messages = session.get("messages", [])
    for role in ("user", "assistant"):
        for msg in messages:
            if not isinstance(msg, dict) or msg.get("role") != role:
                continue
            text = " ".join(str(msg.get("content", "")).split())
            if not text:
                continue
            if len(text) > 44:
                return text[:41].rstrip() + "..."
            return text
    return "New session"
