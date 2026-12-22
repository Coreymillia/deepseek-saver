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

DEFAULT_CONFIG = {
    "timeout_seconds": 600,
    "screensaver": "retro_geometry",
    "run_on_boot": True,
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
    return cfg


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
