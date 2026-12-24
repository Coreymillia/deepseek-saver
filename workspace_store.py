#!/usr/bin/env python3
"""Persistent workspace/session/history store for the DeepSeek Workspace."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import config as appconfig

MAX_RECENT_WORKSPACES = 10
MAX_HISTORY_ENTRIES = 200
MAX_MESSAGES = 400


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


def _default_entry() -> dict:
    return {
        "messages": [],
        "usage": _empty_usage(),
        "cost": 0.0,
        "context_tokens": 0,
        "history": [],
        "mode": "agent",
        "code_confirmed": False,
        "updated": time.time(),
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


def _sanitize_entry(raw) -> dict:
    entry = _default_entry()
    if not isinstance(raw, dict):
        return entry
    entry["messages"] = _sanitize_messages(raw.get("messages"))
    entry["usage"] = _sanitize_usage(raw.get("usage"))
    try:
        entry["cost"] = max(0.0, float(raw.get("cost", 0.0) or 0.0))
    except (TypeError, ValueError):
        entry["cost"] = 0.0
    try:
        entry["context_tokens"] = max(0, int(raw.get("context_tokens", 0) or 0))
    except (TypeError, ValueError):
        entry["context_tokens"] = 0
    history = []
    raw_history = raw.get("history")
    if isinstance(raw_history, list):
        for item in raw_history:
            if isinstance(item, str) and item:
                history.append(item)
    entry["history"] = history[-MAX_HISTORY_ENTRIES:]
    mode = raw.get("mode")
    entry["mode"] = mode if mode in ("agent", "shell") else "agent"
    entry["code_confirmed"] = bool(raw.get("code_confirmed", False))
    updated = raw.get("updated")
    entry["updated"] = float(updated) if isinstance(updated, (int, float)) else time.time()
    return entry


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
        # Trim messages and keep recent workspaces bounded.
        workspaces = store.get("workspaces")
        if isinstance(workspaces, dict):
            for entry in workspaces.values():
                if isinstance(entry, dict):
                    messages = entry.get("messages")
                    if isinstance(messages, list) and len(messages) > MAX_MESSAGES:
                        entry["messages"] = messages[-MAX_MESSAGES:]
                    history = entry.get("history")
                    if isinstance(history, list) and len(history) > MAX_HISTORY_ENTRIES:
                        entry["history"] = history[-MAX_HISTORY_ENTRIES:]
        recent = store.get("recent_workspaces")
        if isinstance(recent, list):
            deduped = []
            for path in recent:
                if isinstance(path, str) and path and path not in deduped:
                    deduped.append(path)
            store["recent_workspaces"] = deduped[:MAX_RECENT_WORKSPACES]
        # Drop workspace entries that are no longer on disk? Keep for history;
        # recent list is enough for browsing.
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


def set_active_workspace(store: dict, workspace: str) -> dict:
    entry = get_entry(store, workspace)
    store["last_workspace"] = workspace
    recent = [p for p in store.get("recent_workspaces", []) if p != workspace]
    recent.insert(0, workspace)
    store["recent_workspaces"] = recent[:MAX_RECENT_WORKSPACES]
    save_store(store)
    return entry


def add_usage(store: dict, workspace: str, usage: dict, cost: float, context_tokens: int) -> None:
    entry = get_entry(store, workspace)
    totals = entry.setdefault("usage", _empty_usage())
    for key in ("input", "output", "cache_read", "total"):
        try:
            totals[key] = max(0, int(totals.get(key, 0) or 0)) + max(
                0, int(usage.get(key, 0) or 0)
            )
        except (TypeError, ValueError):
            totals[key] = int(totals.get(key, 0) or 0)
    try:
        entry["cost"] = max(0.0, float(entry.get("cost", 0.0) or 0.0)) + max(0.0, cost)
    except (TypeError, ValueError):
        entry["cost"] = max(0.0, cost)
    entry["context_tokens"] = max(0, int(context_tokens))
    entry["updated"] = time.time()
    save_store(store)


def reset_entry(store: dict, workspace: str) -> dict:
    entry = get_entry(store, workspace)
    history = entry.get("history", [])
    mode = entry.get("mode", "agent")
    entry.clear()
    entry.update(_default_entry())
    entry["history"] = history
    entry["mode"] = mode
    entry["updated"] = time.time()
    save_store(store)
    return entry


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
