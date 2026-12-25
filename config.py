#!/usr/bin/env python3
"""Paths and configuration helpers for SystemScreensavers."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from savers import SAVERS
from deepseek_models import (
    DEFAULT_WORKSPACE_MODEL,
    MODEL_IDS,
    normalize_model_id,
)
from deepseek_chat import DEFAULT_PERSONA, DEEPSEEK_THINKING_MODES, PERSONA_IDS
from groq_chat import DEFAULT_GROQ_MODEL, normalize_groq_model
from meta_images import DEFAULT_META_MODEL, normalize_meta_model
from adventure_presets import (
    ADVENTURE_PRESET_IDS,
    DEFAULT_ADVENTURE_PRESET,
    normalize_adventure_preset,
)
from ui_theme import THEME_IDS, normalize_theme

CHAT_PROVIDERS = ("deepseek", "groq")
CHAT_PROVIDER_LABELS = {"deepseek": "DeepSeek", "groq": "Groq"}

WORKSPACE_CONFIRM_MODES = ("once", "every")
WORKSPACE_CONFIRM_LABELS = {
    "once": "Once per session",
    "every": "Every edit",
}

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "SystemScreensavers"
CONFIG_PATH = CONFIG_DIR / "config.json"

STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "system-screensaver"
LOG_PATH = STATE_DIR / "daemon.log"
TYPING_STATS_PATH = STATE_DIR / "typing_stats.json"
DEEPSEEK_CHAT_SESSIONS_PATH = STATE_DIR / "deepseek_chat_sessions.json"
DEEPSEEK_CHAT_STATS_PATH = STATE_DIR / "deepseek_chat_stats.json"
DEEPSEEK_ADVENTURE_SESSIONS_PATH = STATE_DIR / "deepseek_adventure_sessions.json"
GROQ_CHAT_SESSIONS_PATH = STATE_DIR / "groq_chat_sessions.json"
GROQ_ADVENTURE_SESSIONS_PATH = STATE_DIR / "groq_adventure_sessions.json"
ILLUSTRATED_ADVENTURE_SESSIONS_PATH = STATE_DIR / "illustrated_adventure_sessions.json"
GROQ_ILLUSTRATED_ADVENTURE_SESSIONS_PATH = (
    STATE_DIR / "groq_illustrated_adventure_sessions.json"
)
ADVENTURE_IMAGES_DIR = STATE_DIR / "adventure_images"
DEEPSEEK_WORKSPACE_STATE_PATH = STATE_DIR / "deepseek_workspace.json"

AUTOSTART_PATH = (
    Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    / "autostart"
    / "system-screensaver.desktop"
)

RUNTIME_DIR = (
    Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
    / "system-screensaver"
)
PID_PATH = RUNTIME_DIR / "daemon.pid"
STATE_PATH = RUNTIME_DIR / "state.json"

DAEMON_SCRIPT = PROJECT_DIR / "screensaverd.py"
CLI_SCRIPT = PROJECT_DIR / "cli.py"
SCREENSAVER_SCRIPT = PROJECT_DIR / "screensaver.py"

TETRIS_KEY_DEFAULTS = {
    "tetris_key_left": "left",
    "tetris_key_right": "right",
    "tetris_key_soft_drop": "down",
    "tetris_key_hard_drop": "space",
    "tetris_key_rotate_cw": "x",
    "tetris_key_rotate_ccw": "z",
    "tetris_key_hold": "c",
}

NAMED_KEY_TOKENS = ("left", "right", "up", "down", "space", "enter", "tab", "shift", "ctrl", "alt")
KEY_DISPLAY = {
    "left": "←",
    "right": "→",
    "up": "↑",
    "down": "↓",
    "space": "SPACE",
    "enter": "ENTER",
    "tab": "TAB",
    "shift": "SHIFT",
    "ctrl": "CTRL",
    "alt": "ALT",
}

DEFAULT_CONFIG = {
    "timeout_seconds": 600,
    "screensaver": "retro_geometry",
    "run_on_boot": True,
    "deepseek_dot": False,
    "deepseek_dot_size": 4,
    "deepseek_clock": "off",
    "deepseek_holidays": [],
    "deepseek_api_key": "",
    "chat_provider": "deepseek",
    "groq_api_key": "",
    "groq_model": DEFAULT_GROQ_MODEL,
    "meta_api_key": "",
    "meta_model": DEFAULT_META_MODEL,
    "deepseek_persona": DEFAULT_PERSONA,
    "deepseek_thinking": "off",
    "deepseek_workspace_model": DEFAULT_WORKSPACE_MODEL,
    "deepseek_workspace_thinking": "off",
    "deepseek_workspace_confirm": "once",
    "deepseek_adventure_preset": DEFAULT_ADVENTURE_PRESET,
    "deepseek_theme": "default",
    "deepseek_chatbot_saver": "",
    "deepseek_chatbot_timeout": 120,
    **TETRIS_KEY_DEFAULTS,
}

SAVER_INFO = SAVERS

def load_config() -> dict:
    """Load config, merging defaults and validating basic values."""
    cfg = dict(DEFAULT_CONFIG)
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            cfg.update(data)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass

    try:
        timeout = int(cfg.get("timeout_seconds", DEFAULT_CONFIG["timeout_seconds"]))
    except (TypeError, ValueError):
        timeout = DEFAULT_CONFIG["timeout_seconds"]
    cfg["timeout_seconds"] = max(1, timeout)

    saver = cfg.get("screensaver", DEFAULT_CONFIG["screensaver"])
    if saver not in SAVERS:
        saver = DEFAULT_CONFIG["screensaver"]
    cfg["screensaver"] = saver
    cfg["run_on_boot"] = bool(cfg.get("run_on_boot", DEFAULT_CONFIG["run_on_boot"]))
    cfg["deepseek_dot"] = bool(cfg.get("deepseek_dot", DEFAULT_CONFIG["deepseek_dot"]))
    try:
        dot_size = int(cfg.get("deepseek_dot_size", DEFAULT_CONFIG["deepseek_dot_size"]))
    except (TypeError, ValueError):
        dot_size = DEFAULT_CONFIG["deepseek_dot_size"]
    cfg["deepseek_dot_size"] = max(2, min(32, dot_size))
    clock_mode = cfg.get("deepseek_clock", DEFAULT_CONFIG["deepseek_clock"])
    if clock_mode not in ("off", "24h", "12h"):
        clock_mode = DEFAULT_CONFIG["deepseek_clock"]
    cfg["deepseek_clock"] = clock_mode
    cfg["deepseek_holidays"] = normalize_holidays(cfg.get("deepseek_holidays"))
    api_key = cfg.get("deepseek_api_key", "")
    cfg["deepseek_api_key"] = api_key.strip() if isinstance(api_key, str) else ""
    provider = cfg.get("chat_provider", "deepseek")
    provider = provider.strip().lower() if isinstance(provider, str) else "deepseek"
    if provider not in CHAT_PROVIDERS:
        provider = "deepseek"
    cfg["chat_provider"] = provider
    groq_key = cfg.get("groq_api_key", "")
    cfg["groq_api_key"] = groq_key.strip() if isinstance(groq_key, str) else ""
    cfg["groq_model"] = normalize_groq_model(cfg.get("groq_model", DEFAULT_GROQ_MODEL))
    meta_key = cfg.get("meta_api_key", "")
    cfg["meta_api_key"] = meta_key.strip() if isinstance(meta_key, str) else ""
    cfg["meta_model"] = normalize_meta_model(cfg.get("meta_model", DEFAULT_META_MODEL))
    persona = cfg.get("deepseek_persona", DEFAULT_PERSONA)
    if persona not in PERSONA_IDS:
        persona = DEFAULT_PERSONA
    cfg["deepseek_persona"] = persona
    thinking = cfg.get("deepseek_thinking", "off")
    thinking = thinking.strip().lower() if isinstance(thinking, str) else "off"
    if thinking not in DEEPSEEK_THINKING_MODES:
        thinking = "off"
    cfg["deepseek_thinking"] = thinking
    workspace_model = cfg.get("deepseek_workspace_model", DEFAULT_WORKSPACE_MODEL)
    if workspace_model not in MODEL_IDS:
        workspace_model = normalize_model_id(workspace_model)
    cfg["deepseek_workspace_model"] = workspace_model
    workspace_thinking = cfg.get("deepseek_workspace_thinking", "off")
    workspace_thinking = (
        workspace_thinking.strip().lower()
        if isinstance(workspace_thinking, str)
        else "off"
    )
    if workspace_thinking not in DEEPSEEK_THINKING_MODES:
        workspace_thinking = "off"
    cfg["deepseek_workspace_thinking"] = workspace_thinking
    workspace_confirm = cfg.get("deepseek_workspace_confirm", "once")
    workspace_confirm = (
        workspace_confirm.strip().lower()
        if isinstance(workspace_confirm, str)
        else "once"
    )
    if workspace_confirm not in WORKSPACE_CONFIRM_MODES:
        workspace_confirm = "once"
    cfg["deepseek_workspace_confirm"] = workspace_confirm
    adventure_preset = cfg.get(
        "deepseek_adventure_preset", DEFAULT_ADVENTURE_PRESET
    )
    if adventure_preset not in ADVENTURE_PRESET_IDS:
        adventure_preset = DEFAULT_ADVENTURE_PRESET
    cfg["deepseek_adventure_preset"] = adventure_preset
    cfg["deepseek_theme"] = normalize_theme(cfg.get("deepseek_theme", "default"))
    chatbot_saver = cfg.get("deepseek_chatbot_saver", "")
    if not isinstance(chatbot_saver, str) or chatbot_saver not in chatbot_saver_options():
        chatbot_saver = ""
    cfg["deepseek_chatbot_saver"] = chatbot_saver
    try:
        chatbot_timeout = int(
            cfg.get("deepseek_chatbot_timeout", DEFAULT_CONFIG["deepseek_chatbot_timeout"])
        )
    except (TypeError, ValueError):
        chatbot_timeout = DEFAULT_CONFIG["deepseek_chatbot_timeout"]
    cfg["deepseek_chatbot_timeout"] = max(5, min(7200, chatbot_timeout))
    for key, default in TETRIS_KEY_DEFAULTS.items():
        cfg[key] = normalize_key_token(cfg.get(key, default), default)
    return cfg


def normalize_key_token(value, default: str) -> str:
    """Normalize a Tetris key binding to an internal token."""
    if not isinstance(value, str):
        return default
    token = value.strip().lower()
    aliases = {"return": "enter", "control": "ctrl", "arrowleft": "left", "arrowright": "right", "arrowup": "up", "arrowdown": "down"}
    token = aliases.get(token, token)
    if token in NAMED_KEY_TOKENS:
        return token
    if len(token) == 1 and token.isalnum():
        return token
    return default


def format_key_token(token: str) -> str:
    """Human-friendly label for a key token."""
    if token in KEY_DISPLAY:
        return KEY_DISPLAY[token]
    if len(token) == 1:
        return token.upper()
    return token.upper()


def is_interactive_saver(name: str) -> bool:
    return bool(SAVERS.get(name, {}).get("interactive", False))


def chatbot_saver_options() -> list[str]:
    """Passive non-DeepSeek savers selectable as the chatbot idle effect."""
    return [
        name
        for name, info in SAVERS.items()
        if not info.get("interactive", False) and not name.startswith("deepseek_")
    ]


def chatbot_saver_label(name: str) -> str:
    if not name:
        return "Off"
    info = SAVERS.get(name)
    return info["name"] if info else "Off"


def chat_provider_label(provider: str) -> str:
    return CHAT_PROVIDER_LABELS.get(provider, CHAT_PROVIDER_LABELS["deepseek"])


def normalize_holidays(value) -> list[str]:
    """Keep only valid ISO dates, deduplicated and sorted."""
    if not isinstance(value, (list, tuple, set)):
        return []
    from datetime import date

    valid: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            continue
        text = item.strip()
        try:
            date.fromisoformat(text)
        except ValueError:
            continue
        valid.add(text)
    return sorted(valid)


def save_config(cfg: dict) -> None:
    """Persist config atomically."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(CONFIG_PATH)
    try:
        os.chmod(CONFIG_PATH, 0o600)
    except OSError:
        pass


def ensure_state_dir() -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)


def ensure_runtime_dir() -> None:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)


def autostart_enabled() -> bool:
    return AUTOSTART_PATH.is_file()


def set_autostart(enabled: bool) -> None:
    """Enable or disable the desktop-session autostart entry."""
    if enabled:
        AUTOSTART_PATH.parent.mkdir(parents=True, exist_ok=True)
        AUTOSTART_PATH.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=System Screensaver\n"
            "Comment=Idle screensaver for the HDMI desktop\n"
            f"Exec=/usr/bin/python3 {DAEMON_SCRIPT}\n"
            f"Path={PROJECT_DIR}\n"
            "Terminal=false\n"
            "NoDisplay=true\n"
            "X-GNOME-Autostart-enabled=true\n",
            encoding="utf-8",
        )
    else:
        try:
            AUTOSTART_PATH.unlink()
        except FileNotFoundError:
            pass


def format_timeout(seconds: int) -> str:
    if seconds % 60 == 0:
        minutes = seconds // 60
        return f"{minutes} minute" if minutes == 1 else f"{minutes} minutes"
    return f"{seconds} seconds"


def parse_timeout(value: str) -> int:
    """Parse a user timeout value. Bare numbers are minutes; suffixes s/m/h allowed."""
    text = value.strip().lower()
    if not text:
        raise ValueError("empty timeout")
    multiplier = 60
    if text[-1] in ("s", "m", "h"):
        suffix = text[-1]
        text = text[:-1]
        multiplier = {"s": 1, "m": 60, "h": 3600}[suffix]
    try:
        number = float(text)
    except ValueError as exc:
        raise ValueError(f"invalid timeout: {value!r}") from exc
    seconds = int(round(number * multiplier))
    if seconds < 1:
        raise ValueError("timeout must be at least 1 second")
    return seconds
