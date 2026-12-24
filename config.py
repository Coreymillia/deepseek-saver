#!/usr/bin/env python3
"""Paths and configuration helpers for SystemScreensavers."""

from __future__ import annotations

import json
import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "SystemScreensavers"
CONFIG_PATH = CONFIG_DIR / "config.json"

STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "system-screensaver"
LOG_PATH = STATE_DIR / "daemon.log"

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
    **TETRIS_KEY_DEFAULTS,
}

SAVER_INFO = {
    "retro_geometry": {
        "name": "Retro Geometry",
        "description": "Classic 1990s geometric shapes and colors",
    },
    "bouncing_balls": {
        "name": "Bouncing Balls",
        "description": "Classic bouncing balls with neon trails and glow",
    },
    "kaleidoscope": {
        "name": "Kaleidoscope",
        "description": "Symmetrical mirrored patterns rotating slowly",
    },
    "sierpinski": {
        "name": "Sierpinski Triangle",
        "description": "Chaos-game fractal triangle forming in color",
    },
    "campfire": {
        "name": "Campfire",
        "description": "Full-screen flickering fire with rising sparks",
    },
    "dragon_curve": {
        "name": "Dragon Curve",
        "description": "Growing neon Heighway dragon curve",
    },
    "matrix_rain": {
        "name": "Matrix Rain",
        "description": "Classic green falling glyph streams",
    },
    "raindrops": {
        "name": "Raindrops",
        "description": "Realistic rain with splashes and puddles",
    },
    "neon_rain": {
        "name": "Neon Rain",
        "description": "Tiny neon green and blue shapes falling densely",
    },
    "plasma_field": {
        "name": "Plasma Field",
        "description": "Retro mathematical plasma colors flowing smoothly",
    },
    "julia_set": {
        "name": "Julia Set",
        "description": "Morphing animated fractal in psychedelic colors",
    },
    "snowy_hills": {
        "name": "Snowy Hills",
        "description": "Falling snow piling up on rolling hills under a winter sky",
    },
    "merry_christmas": {
        "name": "Merry Christmas",
        "description": "Glowing holiday greeting with string lights and snow",
    },
    "holiday_candy": {
        "name": "Holiday Candy",
        "description": "Bouncing peppermints and wrapped candies with Happy Holidays greeting",
    },
    "bouncing_pumpkins": {
        "name": "Bouncing Pumpkins",
        "description": "Glowing jack-o'-lanterns bouncing with ember trails and sparks",
    },
    "haunted_house": {
        "name": "Haunted House",
        "description": "Moonlit haunted house with flickering windows, bats, and fog",
    },
    "halloween_skull": {
        "name": "Happy Halloween Skull",
        "description": "Glowing skull with pulsing eyes, mist, and Happy Halloween greeting",
    },
    "tetris_demo": {
        "name": "Tetris Demo",
        "description": "CPU plays a continuous demo game of Tetris with score panel",
    },
    "tetrimino_bounce": {
        "name": "Bouncing Tetriminos",
        "description": "Spinning Tetris pieces bouncing with trails and sparks",
    },
    "tetris_rain": {
        "name": "Tetris Rain",
        "description": "Matrix-style rain made of falling tetrimino shapes",
    },
    "tetris_vs_cpu": {
        "name": "Tetris vs CPU",
        "description": "Interactive human vs CPU Tetris (Enter to play, Esc to exit)",
        "interactive": True,
    },
}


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
    if saver not in SAVER_INFO:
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
    return bool(SAVER_INFO.get(name, {}).get("interactive", False))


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
    tmp.replace(CONFIG_PATH)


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
