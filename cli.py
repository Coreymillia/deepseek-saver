#!/usr/bin/env python3
"""Command-line control and settings menu for SystemScreensavers."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import config as appconfig  # noqa: E402
import holiday_sync  # noqa: E402
from overlay import deepseek_state  # noqa: E402
from savers import SAVERS  # noqa: E402
from deepseek_models import MODEL_IDS, model_name  # noqa: E402
from adventure_presets import (  # noqa: E402
    ADVENTURE_PRESET_IDS,
    TEXT_ADVENTURE_PRESETS,
    adventure_preset_name,
)
from ui_theme import THEME_IDS, theme_label  # noqa: E402
from groq_chat import (  # noqa: E402
    DEFAULT_GROQ_MODEL,
    GROQ_FREE_RPD,
    GROQ_FREE_RPM,
    GROQ_FREE_TPD,
    GROQ_FREE_TPM,
    GROQ_MODEL_IDS,
    groq_model_name,
)
from meta_images import (  # noqa: E402
    DEFAULT_META_MODEL,
    META_IMAGE_COST_NOTE,
    META_MODEL_IDS,
    meta_model_name,
)
from deepseek_chat import (  # noqa: E402
    DEEPSEEK_THINKING_LABELS,
    DEEPSEEK_THINKING_MODES,
    PERSONAS,
    PERSONA_IDS,
    persona_name,
)

CLOCK_MODES = ("off", "24h", "12h")
CLOCK_LABELS = {"off": "Off", "24h": "24h UTC", "12h": "12h UTC"}


# ---------------------------------------------------------------------------
# Process helpers
# ---------------------------------------------------------------------------

def read_pid() -> int | None:
    try:
        pid = int(appconfig.PID_PATH.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    if pid <= 0:
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except PermissionError:
        pass
    # Make sure it is actually our daemon (guards against PID reuse).
    try:
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", "replace")
        if "screensaverd.py" not in cmdline:
            return None
    except OSError:
        return None
    return pid


def daemon_running() -> int | None:
    return read_pid()


def read_state() -> dict:
    try:
        return json.loads(appconfig.STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def start_daemon(quiet: bool = False) -> bool:
    if daemon_running():
        if not quiet:
            print(f"Screensaver daemon is already running (PID {daemon_running()}).")
        return True
    appconfig.ensure_state_dir()
    appconfig.ensure_runtime_dir()
    try:
        subprocess.Popen(
            [sys.executable, str(appconfig.DAEMON_SCRIPT)],
            cwd=str(PROJECT_DIR),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as exc:
        print(f"Failed to start daemon: {exc}", file=sys.stderr)
        return False

    for _ in range(30):
        time.sleep(0.1)
        if daemon_running():
            if not quiet:
                print(f"Screensaver daemon started (PID {daemon_running()}).")
            return True
    print("Screensaver daemon did not start; check the log.", file=sys.stderr)
    return False


def stop_daemon(quiet: bool = False) -> bool:
    pid = daemon_running()
    if not pid:
        if not quiet:
            print("Screensaver daemon is not running.")
        return True
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return True
    except OSError as exc:
        print(f"Failed to stop daemon: {exc}", file=sys.stderr)
        return False
    for _ in range(40):
        time.sleep(0.1)
        if not daemon_running():
            if not quiet:
                print("Screensaver daemon stopped.")
            return True
    print(f"Daemon (PID {pid}) did not stop in time.", file=sys.stderr)
    return False


def refresh_holidays(cfg: dict) -> tuple[int, int, list[str]]:
    """Fetch current and next year's Chinese holidays into cfg."""
    year = datetime.now(timezone.utc).year
    fetched, errors = holiday_sync.fetch_china_holidays([year, year + 1])
    before = set(cfg.get("deepseek_holidays", []))
    merged = appconfig.normalize_holidays(list(before) + fetched)
    added = len(set(merged) - before)
    cfg["deepseek_holidays"] = merged
    return added, len(merged), errors


def run_workspace(path: str | None = None) -> int:
    """Launch the DeepSeek Workspace on demand, pausing the idle daemon."""
    appconfig.ensure_runtime_dir()
    lock_path = appconfig.RUNTIME_DIR / "workspace.lock"
    try:
        lock_fp = open(lock_path, "w", encoding="utf-8")
    except OSError:
        lock_fp = None
    if lock_fp is not None:
        try:
            fcntl.flock(lock_fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock_fp.close()
            return 0
    daemon_was_running = daemon_running() is not None
    if daemon_was_running:
        stop_daemon(quiet=True)
    cmd = [
        sys.executable,
        str(appconfig.SCREENSAVER_SCRIPT),
        "--saver",
        "deepseek_workspace",
    ]
    if path:
        cmd += ["--workspace", path]
    try:
        return subprocess.call(cmd, cwd=str(PROJECT_DIR))
    finally:
        if daemon_was_running:
            start_daemon(quiet=True)
        if lock_fp is not None:
            try:
                fcntl.flock(lock_fp.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                lock_fp.close()
            except OSError:
                pass


def run_preview(saver_name: str | None = None) -> int:
    cfg = appconfig.load_config()
    name = saver_name or cfg["screensaver"]
    if name not in SAVERS:
        print(f"Unknown screensaver {name!r}. Choose from: {', '.join(SAVERS)}", file=sys.stderr)
        return 2
    return subprocess.call(
        [sys.executable, str(appconfig.SCREENSAVER_SCRIPT), "--saver", name],
        cwd=str(PROJECT_DIR),
    )


# ---------------------------------------------------------------------------
# Status output
# ---------------------------------------------------------------------------

def print_status() -> None:
    cfg = appconfig.load_config()
    pid = daemon_running()
    state = read_state()
    saver = cfg["screensaver"]
    saver_name = SAVERS.get(saver, {}).get("name", saver)

    print("System Screensaver")
    print(f"  Timeout:        {appconfig.format_timeout(cfg['timeout_seconds'])}")
    print(f"  Screensaver:    {saver_name} ({saver})")
    boot_state = "On" if appconfig.autostart_enabled() else "Off"
    print(f"  Run on boot:    {boot_state}")
    print(f"  DeepSeek dot:   {'On' if cfg.get('deepseek_dot') else 'Off'} ({cfg.get('deepseek_dot_size', 4)} px)")
    print(f"  DeepSeek clock: {CLOCK_LABELS.get(cfg.get('deepseek_clock', 'off'), 'Off')}")
    holidays = cfg.get("deepseek_holidays", [])
    print(f"  DeepSeek hols:  {len(holidays)} dates (editable in config)")
    phase, _color = deepseek_state(holidays=holidays)
    print(f"  DeepSeek now:   {phase} (UTC)")
    print(f"  Chat provider:  {appconfig.chat_provider_label(cfg.get('chat_provider'))}")
    print(f"  DeepSeek key:   {'Set' if cfg.get('deepseek_api_key') else 'Not set'}")
    print(f"  Groq key:       {'Set' if cfg.get('groq_api_key') else 'Not set'}")
    print(f"  Groq model:     {groq_model_name(cfg.get('groq_model', DEFAULT_GROQ_MODEL))}")
    print(f"  Meta key:       {'Set' if cfg.get('meta_api_key') else 'Not set'}")
    print(f"  Meta image:     {meta_model_name(cfg.get('meta_model', DEFAULT_META_MODEL))}")
    print(f"  Chat persona:   {persona_name(cfg.get('deepseek_persona', 'neutral'))}")
    print(f"  Chat reasoning: {DEEPSEEK_THINKING_LABELS.get(cfg.get('deepseek_thinking', 'off'), 'Off')}")
    print(f"  Workspace model: {model_name(cfg.get('deepseek_workspace_model'))}")
    print(f"  Workspace reason: {DEEPSEEK_THINKING_LABELS.get(cfg.get('deepseek_workspace_thinking', 'off'), 'Off')}")
    print(f"  Workspace confirm: {appconfig.WORKSPACE_CONFIRM_LABELS.get(cfg.get('deepseek_workspace_confirm', 'once'), 'Once per session')}")
    print(f"  UI theme:       {theme_label(cfg.get('deepseek_theme'))}")
    print(f"  Chatbot saver:  {appconfig.chatbot_saver_label(cfg.get('deepseek_chatbot_saver'))}")
    print(f"  Chatbot idle:   {appconfig.format_timeout(cfg.get('deepseek_chatbot_timeout', 120))}")
    print(f"  Daemon:         running (PID {pid})" if pid else "  Daemon:         stopped")
    if pid and state.get("screensaver_active"):
        print("  Currently:      screensaver active")
    print(f"  Config file:    {appconfig.CONFIG_PATH}")
    print(f"  Autostart file: {appconfig.AUTOSTART_PATH}")
    print(f"  Log file:       {appconfig.LOG_PATH}")


# ---------------------------------------------------------------------------
# Interactive curses menu
# ---------------------------------------------------------------------------

def interactive_settings() -> int:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print_status()
        return 0
    try:
        import curses
    except ImportError:
        print_status()
        return 0

    def draw_menu(stdscr, items, selected, message, title=" System Screensaver "):
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        cfg = appconfig.load_config()
        pid = daemon_running()

        def safe_add(y, x, text, attr=0):
            if 0 <= y < h and 0 <= x < w:
                try:
                    stdscr.addnstr(y, x, text, max(0, w - x - 1), attr)
                except curses.error:
                    pass

        safe_add(0, max(0, (w - len(title)) // 2), title, curses.A_BOLD)
        safe_add(1, 2, "─" * max(0, w - 4), curses.A_DIM)

        status = f"Daemon: {'running PID ' + str(pid) if pid else 'stopped'}    " \
                 f"Boot: {'on' if appconfig.autostart_enabled() else 'off'}"
        safe_add(2, 2, status, curses.A_DIM)

        start_y = 4
        footer_y = h - 3
        visible = max(1, footer_y - start_y)
        offset = 0
        if len(items) > visible:
            offset = max(0, min(selected - visible // 2, len(items) - visible))
        for row, index in enumerate(range(offset, min(len(items), offset + visible))):
            label, _action = items[index]
            attr = curses.A_REVERSE if index == selected else curses.A_NORMAL
            safe_add(start_y + row, 2, f" {label}".ljust(max(4, w - 5)), attr)

        safe_add(footer_y, 2, "─" * max(0, w - 4), curses.A_DIM)
        footer = "↑/↓ or j/k: select   Enter: change/run   ←/→: adjust/cycle   q: quit"
        if len(items) > visible:
            footer += f"   [{selected + 1}/{len(items)}]"
        safe_add(footer_y + 1, 2, footer, curses.A_DIM)
        if message:
            safe_add(h - 1, 2, message, curses.A_BOLD)
        stdscr.refresh()

    def prompt_number(stdscr, prompt: str, initial: int) -> int | None:
        curses.curs_set(1)
        stdscr.nodelay(False)
        buf = ""
        while True:
            h, w = stdscr.getmaxyx()
            try:
                stdscr.move(h - 1, 0)
                stdscr.clrtoeol()
                stdscr.addnstr(h - 1, 2, f"{prompt} {buf}  (Enter save, Esc cancel)", w - 3)
                stdscr.refresh()
            except curses.error:
                pass
            ch = stdscr.get_wch()
            if ch in ("\n", "\r", curses.KEY_ENTER):
                try:
                    value = int(buf) if buf.strip() else initial
                except ValueError:
                    continue
                curses.curs_set(0)
                return value if value >= 1 else None
            if ch == "\x1b":
                curses.curs_set(0)
                return None
            if ch in ("\b", "\x7f", curses.KEY_BACKSPACE):
                buf = buf[:-1]
            elif isinstance(ch, str) and ch.isdigit():
                buf += ch
            elif len(buf) < 6:
                pass

    def prompt_text(stdscr, prompt: str, mask: bool = True) -> str | None:
        def read_clipboard() -> str | None:
            candidates = (
                ("wl-paste", ["wl-paste", "--no-newline"]),
                ("xclip", ["xclip", "-selection", "clipboard", "-o"]),
                ("xsel", ["xsel", "--clipboard", "--output"]),
            )
            for name, cmd in candidates:
                if shutil.which(name) is None:
                    continue
                try:
                    result = subprocess.run(
                        cmd, capture_output=True, timeout=2, text=True, check=False
                    )
                except Exception:
                    continue
                if result.returncode == 0:
                    return result.stdout
            return None

        def write_terminal(sequence: str) -> None:
            try:
                sys.stdout.write(sequence)
                sys.stdout.flush()
            except OSError:
                pass

        def read_wch(timeout_ms: int | None = None):
            if timeout_ms is None:
                try:
                    return stdscr.get_wch()
                except curses.error:
                    return None
            stdscr.timeout(timeout_ms)
            try:
                value = stdscr.get_wch()
            except curses.error:
                value = None
            finally:
                stdscr.timeout(-1)
            if value == -1:
                return None
            return value

        def append_text(text: str) -> None:
            nonlocal buf
            clean = "".join(
                c for c in text if c.isprintable() and c not in ("\n", "\r")
            )
            if clean:
                buf += clean

        if hasattr(curses, "set_escdelay"):
            try:
                curses.set_escdelay(25)
            except curses.error:
                pass

        curses.curs_set(1)
        stdscr.nodelay(False)
        buf = ""
        # Enable bracketed paste so terminal paste (keys or mouse) arrives intact.
        write_terminal("\x1b[?2004h")
        try:
            while True:
                h, w = stdscr.getmaxyx()
                limit = max(8, w - len(prompt) - 48)
                if mask:
                    shown = "*" * min(len(buf), limit)
                else:
                    shown = buf[-limit:] if len(buf) > limit else buf
                try:
                    stdscr.move(h - 1, 0)
                    stdscr.clrtoeol()
                    stdscr.addnstr(
                        h - 1,
                        2,
                        f"{prompt} {shown}  (Enter save, Esc cancel, Ctrl+V paste, Ctrl+U clear)",
                        w - 3,
                    )
                    stdscr.refresh()
                except curses.error:
                    pass
                try:
                    ch = stdscr.get_wch()
                except curses.error:
                    continue
                except KeyboardInterrupt:
                    return None
                if ch in ("\n", "\r", curses.KEY_ENTER):
                    return buf
                if ch == "\x16":  # Ctrl+V: read the system clipboard.
                    clip = read_clipboard()
                    if clip:
                        append_text(clip)
                    continue
                if ch == "\x1b":
                    # Distinguish a bare Esc (cancel) from an escape sequence
                    # such as the start of a bracketed paste.
                    nxt = read_wch(30)
                    if nxt is None:
                        return None
                    if nxt not in ("[", "O"):
                        return None
                    seq = ""
                    for _ in range(8):
                        c = read_wch(30)
                        if c is None:
                            break
                        if isinstance(c, str):
                            seq += c
                            if c.isalpha() or c == "~":
                                break
                    if nxt == "[" and seq.startswith("200") and seq.endswith("~"):
                        # Bracketed paste: consume until ESC[201~.
                        payload = ""
                        while True:
                            c = read_wch()
                            if c is None:
                                break
                            if c == "\x1b":
                                tail = ""
                                for _ in range(6):
                                    t = read_wch(30)
                                    if t is None:
                                        break
                                    if isinstance(t, str):
                                        tail += t
                                if tail.startswith("[201~"):
                                    break
                                payload += "\x1b" + tail
                            elif isinstance(c, str):
                                payload += c
                        append_text(payload)
                        continue
                    return None
                if ch in ("\b", "\x7f", curses.KEY_BACKSPACE):
                    buf = buf[:-1]
                elif ch == "\x15":  # Ctrl+U: clear.
                    buf = ""
                elif isinstance(ch, str) and ch.isprintable() and ch not in ("\n", "\r"):
                    buf += ch
        finally:
            write_terminal("\x1b[?2004l")
            try:
                curses.curs_set(0)
            except curses.error:
                pass
            try:
                stdscr.timeout(-1)
            except curses.error:
                pass

    def choose_persona(stdscr, current: str) -> str | None:
        names = list(PERSONA_IDS)
        selected = names.index(current) if current in names else 0
        while True:
            stdscr.erase()
            h, w = stdscr.getmaxyx()
            title = " Choose DeepSeek Persona "
            try:
                stdscr.addnstr(0, max(0, (w - len(title)) // 2), title, w - 1, curses.A_BOLD)
                stdscr.addnstr(
                    2,
                    2,
                    f"↑/↓ select   Enter choose   Esc cancel   [{selected + 1}/{len(names)}]",
                    w - 3,
                    curses.A_DIM,
                )
            except curses.error:
                pass
            list_top = 4
            visible = max(1, h - 1 - list_top)
            offset = 0
            if len(names) > visible:
                offset = max(0, min(selected - visible // 2, len(names) - visible))
            for row, index in enumerate(range(offset, min(len(names), offset + visible))):
                persona = PERSONAS[index]
                line = f" {persona['name']}"
                attr = curses.A_REVERSE if index == selected else curses.A_NORMAL
                try:
                    stdscr.addnstr(list_top + row, 2, line.ljust(max(4, w - 5)), w - 4, attr)
                except curses.error:
                    pass
            if len(names) > visible:
                up = "▲" if offset > 0 else " "
                down = "▼" if offset + visible < len(names) else " "
                try:
                    stdscr.addnstr(h - 1, 2, f"{up} more above   {down} more below", w - 3, curses.A_DIM)
                except curses.error:
                    pass
            stdscr.refresh()
            try:
                ch = stdscr.get_wch()
            except curses.error:
                continue
            except KeyboardInterrupt:
                return None
            if ch == curses.KEY_UP or ch == "k":
                selected = (selected - 1) % len(names)
            elif ch == curses.KEY_DOWN or ch == "j":
                selected = (selected + 1) % len(names)
            elif ch == curses.KEY_HOME:
                selected = 0
            elif ch == curses.KEY_END:
                selected = len(names) - 1
            elif ch == curses.KEY_PPAGE:
                selected = max(0, selected - visible)
            elif ch == curses.KEY_NPAGE:
                selected = min(len(names) - 1, selected + visible)
            elif ch in ("\n", "\r", curses.KEY_ENTER):
                return names[selected]
            elif ch in ("\x1b", "q"):
                return None

    def choose_adventure_preset(stdscr, current: str) -> str | None:
        names = list(ADVENTURE_PRESET_IDS)
        selected = names.index(current) if current in names else 0
        while True:
            stdscr.erase()
            h, w = stdscr.getmaxyx()
            title = " Choose Adventure Preset "
            try:
                stdscr.addnstr(0, max(0, (w - len(title)) // 2), title, w - 1, curses.A_BOLD)
                stdscr.addnstr(
                    2,
                    2,
                    f"↑/↓ select   Enter choose   Esc cancel   [{selected + 1}/{len(names)}]",
                    w - 3,
                    curses.A_DIM,
                )
            except curses.error:
                pass
            list_top = 4
            visible = max(1, h - 1 - list_top)
            offset = 0
            if len(names) > visible:
                offset = max(0, min(selected - visible // 2, len(names) - visible))
            for row, index in enumerate(range(offset, min(len(names), offset + visible))):
                preset = TEXT_ADVENTURE_PRESETS[index]
                line = f" {preset['name']} — {preset['tagline']}"
                attr = curses.A_REVERSE if index == selected else curses.A_NORMAL
                try:
                    stdscr.addnstr(list_top + row, 2, line.ljust(max(4, w - 5)), w - 4, attr)
                except curses.error:
                    pass
            if len(names) > visible:
                up = "▲" if offset > 0 else " "
                down = "▼" if offset + visible < len(names) else " "
                try:
                    stdscr.addnstr(h - 1, 2, f"{up} more above   {down} more below", w - 3, curses.A_DIM)
                except curses.error:
                    pass
            stdscr.refresh()
            try:
                ch = stdscr.get_wch()
            except curses.error:
                continue
            except KeyboardInterrupt:
                return None
            if ch == curses.KEY_UP or ch == "k":
                selected = (selected - 1) % len(names)
            elif ch == curses.KEY_DOWN or ch == "j":
                selected = (selected + 1) % len(names)
            elif ch == curses.KEY_HOME:
                selected = 0
            elif ch == curses.KEY_END:
                selected = len(names) - 1
            elif ch == curses.KEY_PPAGE:
                selected = max(0, selected - visible)
            elif ch == curses.KEY_NPAGE:
                selected = min(len(names) - 1, selected + visible)
            elif ch in ("\n", "\r", curses.KEY_ENTER):
                return names[selected]
            elif ch in ("\x1b", "q"):
                return None

    def choose_saver(stdscr, current: str) -> str | None:
        names = list(SAVERS.keys())
        selected = names.index(current) if current in names else 0
        while True:
            stdscr.erase()
            h, w = stdscr.getmaxyx()
            title = " Choose Screensaver "
            try:
                stdscr.addnstr(0, max(0, (w - len(title)) // 2), title, w - 1, curses.A_BOLD)
                stdscr.addnstr(
                    2,
                    2,
                    f"↑/↓ select   Enter choose   Esc cancel   [{selected + 1}/{len(names)}]",
                    w - 3,
                    curses.A_DIM,
                )
            except curses.error:
                pass
            list_top = 4
            visible = max(1, h - 1 - list_top)
            offset = 0
            if len(names) > visible:
                offset = max(0, min(selected - visible // 2, len(names) - visible))
            for row, index in enumerate(range(offset, min(len(names), offset + visible))):
                info = SAVERS[names[index]]
                line = f" {info['name']} — {info['description']}"
                attr = curses.A_REVERSE if index == selected else curses.A_NORMAL
                try:
                    stdscr.addnstr(list_top + row, 2, line.ljust(max(4, w - 5)), w - 4, attr)
                except curses.error:
                    pass
            if len(names) > visible:
                up = "▲" if offset > 0 else " "
                down = "▼" if offset + visible < len(names) else " "
                try:
                    stdscr.addnstr(h - 1, 2, f"{up} more above   {down} more below", w - 3, curses.A_DIM)
                except curses.error:
                    pass
            stdscr.refresh()
            try:
                ch = stdscr.get_wch()
            except curses.error:
                continue
            except KeyboardInterrupt:
                return None
            if ch == curses.KEY_UP or ch == "k":
                selected = (selected - 1) % len(names)
            elif ch == curses.KEY_DOWN or ch == "j":
                selected = (selected + 1) % len(names)
            elif ch == curses.KEY_HOME:
                selected = 0
            elif ch == curses.KEY_END:
                selected = len(names) - 1
            elif ch == curses.KEY_PPAGE:
                selected = max(0, selected - visible)
            elif ch == curses.KEY_NPAGE:
                selected = min(len(names) - 1, selected + visible)
            elif ch in ("\n", "\r", curses.KEY_ENTER):
                return names[selected]
            elif ch in ("\x1b", "q"):
                return None

    def choose_chatbot_saver(stdscr, current: str) -> str | None:
        names = [""] + appconfig.chatbot_saver_options()
        selected = names.index(current) if current in names else 0
        while True:
            stdscr.erase()
            h, w = stdscr.getmaxyx()
            title = " Choose Chatbot Screensaver "
            try:
                stdscr.addnstr(0, max(0, (w - len(title)) // 2), title, w - 1, curses.A_BOLD)
                stdscr.addnstr(
                    2,
                    2,
                    f"↑/↓ select   Enter choose   Esc cancel   [{selected + 1}/{len(names)}]   ", 
                    w - 3,
                    curses.A_DIM,
                )
            except curses.error:
                pass
            list_top = 4
            visible = max(1, h - 1 - list_top)
            offset = 0
            if len(names) > visible:
                offset = max(0, min(selected - visible // 2, len(names) - visible))
            for row, index in enumerate(range(offset, min(len(names), offset + visible))):
                name = names[index]
                if not name:
                    line = " Off — no idle effect"
                else:
                    info = SAVERS[name]
                    line = f" {info['name']} — {info['description']}"
                attr = curses.A_REVERSE if index == selected else curses.A_NORMAL
                try:
                    stdscr.addnstr(list_top + row, 2, line.ljust(max(4, w - 5)), w - 4, attr)
                except curses.error:
                    pass
            if len(names) > visible:
                up = "▲" if offset > 0 else " "
                down = "▼" if offset + visible < len(names) else " "
                try:
                    stdscr.addnstr(h - 1, 2, f"{up} more above   {down} more below", w - 3, curses.A_DIM)
                except curses.error:
                    pass
            stdscr.refresh()
            try:
                ch = stdscr.get_wch()
            except curses.error:
                continue
            except KeyboardInterrupt:
                return None
            if ch == curses.KEY_UP or ch == "k":
                selected = (selected - 1) % len(names)
            elif ch == curses.KEY_DOWN or ch == "j":
                selected = (selected + 1) % len(names)
            elif ch == curses.KEY_HOME:
                selected = 0
            elif ch == curses.KEY_END:
                selected = len(names) - 1
            elif ch == curses.KEY_PPAGE:
                selected = max(0, selected - visible)
            elif ch == curses.KEY_NPAGE:
                selected = min(len(names) - 1, selected + visible)
            elif ch in ("\n", "\r", curses.KEY_ENTER):
                return names[selected]
            elif ch in ("\x1b", "q"):
                return None

    def remap_tetris_keys(stdscr, cfg) -> str:
        actions = [
            ("Move left", "tetris_key_left"),
            ("Move right", "tetris_key_right"),
            ("Soft drop", "tetris_key_soft_drop"),
            ("Hard drop", "tetris_key_hard_drop"),
            ("Rotate clockwise", "tetris_key_rotate_cw"),
            ("Rotate counter-clockwise", "tetris_key_rotate_ccw"),
            ("Hold piece", "tetris_key_hold"),
        ]

        def key_token_from_curses(ch) -> str | None:
            if isinstance(ch, int):
                mapping = {
                    curses.KEY_LEFT: "left",
                    curses.KEY_RIGHT: "right",
                    curses.KEY_UP: "up",
                    curses.KEY_DOWN: "down",
                    curses.KEY_ENTER: "enter",
                }
                return mapping.get(ch)
            if ch in ("\n", "\r"):
                return "enter"
            if ch == "\t":
                return "tab"
            if ch == " ":
                return "space"
            if ch == "\x1b":
                return None
            if isinstance(ch, str) and len(ch) == 1 and ch.isalnum():
                return ch.lower()
            return None

        selected = 0
        message = ""
        items = [(label, key) for label, key in actions] + [
            ("Reset defaults", "__reset__"),
            ("Back", "__back__"),
        ]
        while True:
            stdscr.erase()
            h, w = stdscr.getmaxyx()
            title = " Tetris Controls "
            try:
                stdscr.addnstr(0, max(0, (w - len(title)) // 2), title, w - 1, curses.A_BOLD)
                stdscr.addnstr(2, 2, "↑/↓ select   Enter rebind   Esc back", w - 3, curses.A_DIM)
            except curses.error:
                pass
            for i, (label, key) in enumerate(items):
                if key.startswith("__"):
                    line = f" {label}"
                else:
                    line = f" {label}: {appconfig.format_key_token(cfg.get(key, ''))}"
                attr = curses.A_REVERSE if i == selected else curses.A_NORMAL
                try:
                    stdscr.addnstr(4 + i, 2, line.ljust(max(4, w - 5)), w - 4, attr)
                except curses.error:
                    pass
            if message:
                try:
                    stdscr.addnstr(h - 1, 2, message, w - 3, curses.A_BOLD)
                except curses.error:
                    pass
            stdscr.refresh()
            try:
                ch = stdscr.get_wch()
            except curses.error:
                continue
            except KeyboardInterrupt:
                return ""
            if ch == curses.KEY_UP or ch == "k":
                selected = (selected - 1) % len(items)
            elif ch == curses.KEY_DOWN or ch == "j":
                selected = (selected + 1) % len(items)
            elif ch in ("\x1b", "q", "Q"):
                return message
            elif ch in ("\n", "\r", curses.KEY_ENTER):
                label, key = items[selected]
                if key == "__back__":
                    return message
                if key == "__reset__":
                    for config_key, default in appconfig.TETRIS_KEY_DEFAULTS.items():
                        cfg[config_key] = default
                    appconfig.save_config(cfg)
                    message = "Tetris controls reset to defaults"
                    continue
                message = ""
                try:
                    stdscr.move(h - 1, 0)
                    stdscr.clrtoeol()
                    stdscr.addnstr(h - 1, 2, f"Press new key for {label} (Esc cancel)...", w - 3)
                    stdscr.refresh()
                except curses.error:
                    pass
                try:
                    new_ch = stdscr.get_wch()
                except (curses.error, KeyboardInterrupt):
                    continue
                if isinstance(new_ch, str) and new_ch == "\x1b":
                    message = "Rebind cancelled"
                    continue
                token = key_token_from_curses(new_ch)
                if not token:
                    message = "Unsupported key"
                    continue
                token = appconfig.normalize_key_token(token, cfg.get(key, ""))
                conflict = None
                for other_label, other_key in actions:
                    if other_key != key and cfg.get(other_key) == token:
                        conflict = other_label
                        break
                if conflict:
                    message = f"{appconfig.format_key_token(token)} already used by {conflict}"
                    continue
                cfg[key] = token
                appconfig.save_config(cfg)
                message = f"{label} bound to {appconfig.format_key_token(token)}"
        return message

    def _main(stdscr):
        curses.curs_set(0)
        stdscr.keypad(True)

        def show_status(cfg):
            stdscr.erase()
            h, w = stdscr.getmaxyx()
            lines = [
                " System Screensaver Status",
                " " + "─" * max(0, w - 4),
                f" Timeout:        {appconfig.format_timeout(cfg['timeout_seconds'])}",
                f" Screensaver:    {SAVERS[cfg['screensaver']]['name']} ({cfg['screensaver']})",
                f" Run on boot:    {'On' if appconfig.autostart_enabled() else 'Off'}",
                f" Chat provider:  {appconfig.chat_provider_label(cfg.get('chat_provider'))}",
                f" DeepSeek key:   {'Set' if cfg.get('deepseek_api_key') else 'Not set'}",
                f" Groq key:       {'Set' if cfg.get('groq_api_key') else 'Not set'}",
                f" Groq model:     {groq_model_name(cfg.get('groq_model', DEFAULT_GROQ_MODEL))}",
                f" Meta key:       {'Set' if cfg.get('meta_api_key') else 'Not set'}",
                f" Meta image:     {meta_model_name(cfg.get('meta_model', DEFAULT_META_MODEL))}",
                f" DeepSeek dot:   {'On' if cfg.get('deepseek_dot') else 'Off'} ({cfg.get('deepseek_dot_size', 4)} px)",
                f" DeepSeek clock: {CLOCK_LABELS.get(cfg.get('deepseek_clock', 'off'), 'Off')}",
                f" DeepSeek hols:  {len(cfg.get('deepseek_holidays', []))} dates",
                f" DeepSeek now:   {deepseek_state(holidays=cfg.get('deepseek_holidays', []))[0]} (UTC)",
                f" Chat persona:   {persona_name(cfg.get('deepseek_persona', 'neutral'))}",
                f" Chat reasoning: {DEEPSEEK_THINKING_LABELS.get(cfg.get('deepseek_thinking', 'off'), 'Off')}",
                f" Adventure:      {adventure_preset_name(cfg.get('deepseek_adventure_preset'))}",
                f" Workspace model: {model_name(cfg.get('deepseek_workspace_model'))}",
                f" Workspace reason: {DEEPSEEK_THINKING_LABELS.get(cfg.get('deepseek_workspace_thinking', 'off'), 'Off')}",
                f" Workspace confirm: {appconfig.WORKSPACE_CONFIRM_LABELS.get(cfg.get('deepseek_workspace_confirm', 'once'), 'Once per session')}",
                f" UI theme:       {theme_label(cfg.get('deepseek_theme'))}",
                f" Chatbot saver:  {appconfig.chatbot_saver_label(cfg.get('deepseek_chatbot_saver'))}",
                f" Chatbot idle:   {appconfig.format_timeout(cfg.get('deepseek_chatbot_timeout', 120))}",
            ]
            pid = daemon_running()
            lines.append(f" Daemon:         running (PID {pid})" if pid else " Daemon:         stopped")
            state = read_state()
            if pid and state.get("screensaver_active"):
                lines.append(" Currently:      screensaver active")
            lines += [
                f" Config:         {appconfig.CONFIG_PATH}",
                f" Autostart:      {appconfig.AUTOSTART_PATH}",
                f" Log:            {appconfig.LOG_PATH}",
                "",
                " Press any key to return",
            ]
            for i, line in enumerate(lines[: h - 1]):
                try:
                    stdscr.addnstr(i, 0, line, w - 1)
                except curses.error:
                    pass
            stdscr.refresh()
            stdscr.nodelay(False)
            try:
                stdscr.get_wch()
            except curses.error:
                pass

        def menu_loop(title, items_fn, on_cycle, on_enter):
            selected = 0
            message = ""
            while True:
                cfg = appconfig.load_config()
                items = items_fn(cfg)
                if selected >= len(items):
                    selected = max(0, len(items) - 1)
                draw_menu(stdscr, items, selected, message, title)
                message = ""
                try:
                    ch = stdscr.get_wch()
                except curses.error:
                    continue
                except KeyboardInterrupt:
                    return "__quit__"
                action = items[selected][1]
                if ch == curses.KEY_UP or ch == "k":
                    selected = (selected - 1) % len(items)
                elif ch == curses.KEY_DOWN or ch == "j":
                    selected = (selected + 1) % len(items)
                elif ch in ("q", "Q"):
                    return "__quit__"
                elif ch == curses.KEY_LEFT or ch == curses.KEY_RIGHT:
                    msg = on_cycle(ch, action, cfg)
                    if msg is not None:
                        message = msg
                elif ch in ("\n", "\r", curses.KEY_ENTER):
                    result = on_enter(action, cfg)
                    if result == "__quit__":
                        return "__quit__"
                    if result == "__back__":
                        return message
                    if isinstance(result, str):
                        message = result

        def preview_current_saver(stdscr, cfg):
            curses.def_prog_mode()
            curses.endwin()
            try:
                run_preview(cfg["screensaver"])
            except Exception as exc:
                message = f"Preview failed: {exc}"
            else:
                message = "Preview closed"
            curses.reset_prog_mode()
            curses.curs_set(0)
            stdscr.keypad(True)
            stdscr.clear()
            return message

        # --- Screensaver category ---
        def screensaver_items(cfg):
            return [
                (f"Timeout: {appconfig.format_timeout(cfg['timeout_seconds'])}", "timeout"),
                (f"Screensaver: {SAVERS[cfg['screensaver']]['name']}", "saver"),
                (f"Chatbot screensaver: {appconfig.chatbot_saver_label(cfg.get('deepseek_chatbot_saver'))}", "chatbot_saver"),
                (f"Chatbot idle timeout: {appconfig.format_timeout(cfg.get('deepseek_chatbot_timeout', 120))}", "chatbot_timeout"),
                (f"Run on boot: {'On' if appconfig.autostart_enabled() else 'Off'}", "boot"),
                ("Preview now", "preview"),
                ("Back", "__back__"),
            ]

        def screensaver_cycle(ch, action, cfg):
            if action == "timeout":
                minutes = max(1, round(cfg["timeout_seconds"] / 60))
                minutes += 1 if ch == curses.KEY_RIGHT else -1
                minutes = max(1, minutes)
                cfg["timeout_seconds"] = minutes * 60
                appconfig.save_config(cfg)
                return f"Timeout set to {appconfig.format_timeout(cfg['timeout_seconds'])}"
            if action == "saver":
                names = list(SAVERS.keys())
                current = cfg["screensaver"]
                index = names.index(current) if current in names else 0
                index = (index + (1 if ch == curses.KEY_RIGHT else -1)) % len(names)
                name = names[index]
                cfg["screensaver"] = name
                appconfig.save_config(cfg)
                return f"Screensaver set to {SAVERS[name]['name']}"
            if action == "chatbot_saver":
                names = [""] + appconfig.chatbot_saver_options()
                current = cfg.get("deepseek_chatbot_saver", "")
                index = names.index(current) if current in names else 0
                index = (index + (1 if ch == curses.KEY_RIGHT else -1)) % len(names)
                name = names[index]
                cfg["deepseek_chatbot_saver"] = name
                appconfig.save_config(cfg)
                return f"Chatbot screensaver set to {appconfig.chatbot_saver_label(name)}"
            if action == "chatbot_timeout":
                minutes = max(1, round(int(cfg.get("deepseek_chatbot_timeout", 120)) / 60))
                minutes += 1 if ch == curses.KEY_RIGHT else -1
                minutes = max(1, min(120, minutes))
                cfg["deepseek_chatbot_timeout"] = minutes * 60
                appconfig.save_config(cfg)
                return f"Chatbot idle timeout set to {appconfig.format_timeout(cfg['deepseek_chatbot_timeout'])}"
            return None

        def screensaver_enter(action, cfg):
            if action == "__back__":
                return "__back__"
            if action == "timeout":
                current_minutes = max(1, round(cfg["timeout_seconds"] / 60))
                value = prompt_number(
                    stdscr, f"Timeout in minutes [{current_minutes}]:", current_minutes
                )
                if value is not None:
                    cfg["timeout_seconds"] = value * 60
                    appconfig.save_config(cfg)
                    return f"Timeout set to {appconfig.format_timeout(cfg['timeout_seconds'])}"
            elif action == "saver":
                name = choose_saver(stdscr, cfg["screensaver"])
                if name:
                    cfg["screensaver"] = name
                    appconfig.save_config(cfg)
                    return f"Screensaver set to {SAVERS[name]['name']}"
            elif action == "chatbot_saver":
                name = choose_chatbot_saver(stdscr, cfg.get("deepseek_chatbot_saver", ""))
                if name is not None:
                    cfg["deepseek_chatbot_saver"] = name
                    appconfig.save_config(cfg)
                    return f"Chatbot screensaver set to {appconfig.chatbot_saver_label(name)}"
            elif action == "chatbot_timeout":
                current_minutes = max(
                    1, round(int(cfg.get("deepseek_chatbot_timeout", 120)) / 60)
                )
                value = prompt_number(
                    stdscr,
                    f"Chatbot idle timeout in minutes [{current_minutes}]:",
                    current_minutes,
                )
                if value is not None:
                    value = max(1, min(120, value))
                    cfg["deepseek_chatbot_timeout"] = value * 60
                    appconfig.save_config(cfg)
                    return f"Chatbot idle timeout set to {appconfig.format_timeout(cfg['deepseek_chatbot_timeout'])}"
            elif action == "boot":
                enabled = not appconfig.autostart_enabled()
                appconfig.set_autostart(enabled)
                cfg["run_on_boot"] = enabled
                appconfig.save_config(cfg)
                if enabled:
                    return "Run on boot enabled (also starts on next login)"
                return "Run on boot disabled (current daemon still running)"
            elif action == "preview":
                return preview_current_saver(stdscr, cfg)
            return None

        # --- DeepSeek category ---
        def deepseek_items(cfg):
            return [
                (f"DeepSeek API key: {'Set' if cfg.get('deepseek_api_key') else 'Not set'}", "deepseek_api_key"),
                (f"Theme: {theme_label(cfg.get('deepseek_theme'))}", "deepseek_theme"),
                (f"Chat persona: {persona_name(cfg.get('deepseek_persona', 'neutral'))}", "deepseek_persona"),
                (f"Chat reasoning: {DEEPSEEK_THINKING_LABELS.get(cfg.get('deepseek_thinking', 'off'), 'Off')}", "deepseek_thinking"),
                (f"Adventure preset: {adventure_preset_name(cfg.get('deepseek_adventure_preset'))}", "deepseek_adventure_preset"),
                (f"Workspace model: {model_name(cfg.get('deepseek_workspace_model'))}", "deepseek_workspace_model"),
                (f"Workspace reasoning: {DEEPSEEK_THINKING_LABELS.get(cfg.get('deepseek_workspace_thinking', 'off'), 'Off')}", "deepseek_workspace_thinking"),
                (f"Workspace confirm: {appconfig.WORKSPACE_CONFIRM_LABELS.get(cfg.get('deepseek_workspace_confirm', 'once'), 'Once per session')}", "deepseek_workspace_confirm"),
                ("Open DeepSeek Workspace (Ctrl+Alt+D)", "workspace"),
                (f"DeepSeek dot: {'On' if cfg.get('deepseek_dot') else 'Off'}", "deepseek_dot"),
                (f"DeepSeek dot size: {cfg.get('deepseek_dot_size', 4)} px", "deepseek_dot_size"),
                (f"DeepSeek clock: {CLOCK_LABELS.get(cfg.get('deepseek_clock', 'off'), 'Off')}", "deepseek_clock"),
                (f"DeepSeek holidays: {len(cfg.get('deepseek_holidays', []))} dates (Enter: refresh)", "deepseek_holidays"),
                ("Back", "__back__"),
            ]

        def deepseek_cycle(ch, action, cfg):
            right = ch == curses.KEY_RIGHT
            if action == "deepseek_dot":
                cfg["deepseek_dot"] = not cfg.get("deepseek_dot", False)
                appconfig.save_config(cfg)
                return f"DeepSeek dot {'enabled' if cfg['deepseek_dot'] else 'disabled'}"
            if action == "deepseek_dot_size":
                size = int(cfg.get("deepseek_dot_size", 4))
                size += 1 if right else -1
                cfg["deepseek_dot_size"] = max(2, min(32, size))
                appconfig.save_config(cfg)
                return f"DeepSeek dot size: {cfg['deepseek_dot_size']} px"
            if action == "deepseek_theme":
                current = cfg.get("deepseek_theme", "default")
                index = THEME_IDS.index(current) if current in THEME_IDS else 0
                index = (index + (1 if right else -1)) % len(THEME_IDS)
                cfg["deepseek_theme"] = THEME_IDS[index]
                appconfig.save_config(cfg)
                return f"Theme: {theme_label(cfg['deepseek_theme'])}"
            if action == "deepseek_clock":
                current = cfg.get("deepseek_clock", "off")
                index = CLOCK_MODES.index(current) if current in CLOCK_MODES else 0
                index = (index + (1 if right else -1)) % len(CLOCK_MODES)
                cfg["deepseek_clock"] = CLOCK_MODES[index]
                appconfig.save_config(cfg)
                return f"DeepSeek clock: {CLOCK_LABELS[cfg['deepseek_clock']]}"
            if action == "deepseek_persona":
                current = cfg.get("deepseek_persona", "neutral")
                index = PERSONA_IDS.index(current) if current in PERSONA_IDS else 0
                index = (index + (1 if right else -1)) % len(PERSONA_IDS)
                cfg["deepseek_persona"] = PERSONA_IDS[index]
                appconfig.save_config(cfg)
                return f"Chat persona: {persona_name(cfg['deepseek_persona'])}"
            if action == "deepseek_thinking":
                current = cfg.get("deepseek_thinking", "off")
                index = DEEPSEEK_THINKING_MODES.index(current) if current in DEEPSEEK_THINKING_MODES else 0
                index = (index + (1 if right else -1)) % len(DEEPSEEK_THINKING_MODES)
                cfg["deepseek_thinking"] = DEEPSEEK_THINKING_MODES[index]
                appconfig.save_config(cfg)
                return f"Chat reasoning: {DEEPSEEK_THINKING_LABELS[cfg['deepseek_thinking']]}"
            if action == "deepseek_adventure_preset":
                current = cfg.get("deepseek_adventure_preset", ADVENTURE_PRESET_IDS[0])
                index = ADVENTURE_PRESET_IDS.index(current) if current in ADVENTURE_PRESET_IDS else 0
                index = (index + (1 if right else -1)) % len(ADVENTURE_PRESET_IDS)
                cfg["deepseek_adventure_preset"] = ADVENTURE_PRESET_IDS[index]
                appconfig.save_config(cfg)
                return f"Adventure preset: {adventure_preset_name(cfg['deepseek_adventure_preset'])}"
            if action == "deepseek_workspace_model":
                current = cfg.get("deepseek_workspace_model", MODEL_IDS[0])
                index = MODEL_IDS.index(current) if current in MODEL_IDS else 0
                index = (index + (1 if right else -1)) % len(MODEL_IDS)
                cfg["deepseek_workspace_model"] = MODEL_IDS[index]
                appconfig.save_config(cfg)
                return f"Workspace model: {model_name(cfg['deepseek_workspace_model'])}"
            if action == "deepseek_workspace_thinking":
                current = cfg.get("deepseek_workspace_thinking", "off")
                index = DEEPSEEK_THINKING_MODES.index(current) if current in DEEPSEEK_THINKING_MODES else 0
                index = (index + (1 if right else -1)) % len(DEEPSEEK_THINKING_MODES)
                cfg["deepseek_workspace_thinking"] = DEEPSEEK_THINKING_MODES[index]
                appconfig.save_config(cfg)
                return f"Workspace reasoning: {DEEPSEEK_THINKING_LABELS[cfg['deepseek_workspace_thinking']]}"
            if action == "deepseek_workspace_confirm":
                modes = list(appconfig.WORKSPACE_CONFIRM_MODES)
                current = cfg.get("deepseek_workspace_confirm", "once")
                index = modes.index(current) if current in modes else 0
                index = (index + (1 if right else -1)) % len(modes)
                cfg["deepseek_workspace_confirm"] = modes[index]
                appconfig.save_config(cfg)
                return f"Workspace confirm: {appconfig.WORKSPACE_CONFIRM_LABELS[cfg['deepseek_workspace_confirm']]}"
            return None

        def deepseek_enter(action, cfg):
            if action == "__back__":
                return "__back__"
            if action == "deepseek_dot":
                cfg["deepseek_dot"] = not cfg.get("deepseek_dot", False)
                appconfig.save_config(cfg)
                return f"DeepSeek dot {'enabled' if cfg['deepseek_dot'] else 'disabled'}"
            if action == "deepseek_dot_size":
                value = prompt_number(
                    stdscr,
                    f"DeepSeek dot radius in px (2-32) [{cfg.get('deepseek_dot_size', 4)}]:",
                    int(cfg.get("deepseek_dot_size", 4)),
                )
                if value is not None:
                    cfg["deepseek_dot_size"] = max(2, min(32, value))
                    appconfig.save_config(cfg)
                    return f"DeepSeek dot size: {cfg['deepseek_dot_size']} px"
                return None
            if action == "deepseek_theme":
                current = cfg.get("deepseek_theme", "default")
                index = THEME_IDS.index(current) if current in THEME_IDS else 0
                index = (index + 1) % len(THEME_IDS)
                cfg["deepseek_theme"] = THEME_IDS[index]
                appconfig.save_config(cfg)
                return f"Theme: {theme_label(cfg['deepseek_theme'])}"
            if action == "deepseek_clock":
                current = cfg.get("deepseek_clock", "off")
                index = CLOCK_MODES.index(current) if current in CLOCK_MODES else 0
                index = (index + 1) % len(CLOCK_MODES)
                cfg["deepseek_clock"] = CLOCK_MODES[index]
                appconfig.save_config(cfg)
                return f"DeepSeek clock: {CLOCK_LABELS[cfg['deepseek_clock']]}"
            if action == "deepseek_holidays":
                added, total, errors = refresh_holidays(cfg)
                appconfig.save_config(cfg)
                message = f"Holidays refreshed: {total} dates (+{added})" if total else "Holiday refresh failed"
                if errors:
                    message += " (some years unavailable)"
                return message
            if action == "deepseek_api_key":
                value = prompt_text(
                    stdscr,
                    f"DeepSeek API key ({'currently set' if cfg.get('deepseek_api_key') else 'not set'}):",
                    mask=True,
                )
                if value is not None and value.strip():
                    cfg["deepseek_api_key"] = value.strip()
                    appconfig.save_config(cfg)
                    return "DeepSeek API key saved"
                if value is not None:
                    return "DeepSeek API key unchanged"
                return None
            if action == "deepseek_persona":
                persona = choose_persona(stdscr, cfg.get("deepseek_persona", "neutral"))
                if persona:
                    cfg["deepseek_persona"] = persona
                    appconfig.save_config(cfg)
                    return f"Chat persona: {persona_name(persona)}"
                return None
            if action == "deepseek_thinking":
                current = cfg.get("deepseek_thinking", "off")
                index = DEEPSEEK_THINKING_MODES.index(current) if current in DEEPSEEK_THINKING_MODES else 0
                index = (index + 1) % len(DEEPSEEK_THINKING_MODES)
                cfg["deepseek_thinking"] = DEEPSEEK_THINKING_MODES[index]
                appconfig.save_config(cfg)
                return f"Chat reasoning: {DEEPSEEK_THINKING_LABELS[cfg['deepseek_thinking']]}"
            if action == "deepseek_adventure_preset":
                preset = choose_adventure_preset(stdscr, cfg.get("deepseek_adventure_preset"))
                if preset:
                    cfg["deepseek_adventure_preset"] = preset
                    appconfig.save_config(cfg)
                    return f"Adventure preset: {adventure_preset_name(preset)}"
                return None
            if action == "deepseek_workspace_model":
                current = cfg.get("deepseek_workspace_model", MODEL_IDS[0])
                index = MODEL_IDS.index(current) if current in MODEL_IDS else 0
                index = (index + 1) % len(MODEL_IDS)
                cfg["deepseek_workspace_model"] = MODEL_IDS[index]
                appconfig.save_config(cfg)
                return f"Workspace model: {model_name(cfg['deepseek_workspace_model'])}"
            if action == "deepseek_workspace_thinking":
                current = cfg.get("deepseek_workspace_thinking", "off")
                index = DEEPSEEK_THINKING_MODES.index(current) if current in DEEPSEEK_THINKING_MODES else 0
                index = (index + 1) % len(DEEPSEEK_THINKING_MODES)
                cfg["deepseek_workspace_thinking"] = DEEPSEEK_THINKING_MODES[index]
                appconfig.save_config(cfg)
                return f"Workspace reasoning: {DEEPSEEK_THINKING_LABELS[cfg['deepseek_workspace_thinking']]}"
            if action == "deepseek_workspace_confirm":
                modes = list(appconfig.WORKSPACE_CONFIRM_MODES)
                current = cfg.get("deepseek_workspace_confirm", "once")
                index = modes.index(current) if current in modes else 0
                index = (index + 1) % len(modes)
                cfg["deepseek_workspace_confirm"] = modes[index]
                appconfig.save_config(cfg)
                return f"Workspace confirm: {appconfig.WORKSPACE_CONFIRM_LABELS[cfg['deepseek_workspace_confirm']]}"
            if action == "workspace":
                curses.def_prog_mode()
                curses.endwin()
                try:
                    run_workspace()
                except Exception as exc:
                    message = f"Workspace failed: {exc}"
                else:
                    message = "Workspace closed"
                curses.reset_prog_mode()
                curses.curs_set(0)
                stdscr.keypad(True)
                stdscr.clear()
                return message
            return None

        # --- Groq category ---
        def groq_items(cfg):
            caps = (
                f"{GROQ_FREE_RPM} RPM · {GROQ_FREE_RPD}/day · "
                f"{GROQ_FREE_TPM // 1000}K TPM · {GROQ_FREE_TPD // 1000}K/day"
            )
            return [
                (f"Groq API key: {'Set' if cfg.get('groq_api_key') else 'Not set'}", "groq_api_key"),
                (f"Groq model: {groq_model_name(cfg.get('groq_model', DEFAULT_GROQ_MODEL))}", "groq_model"),
                (f"Free caps: {caps}", "groq_caps"),
                ("Back", "__back__"),
            ]

        def groq_cycle(ch, action, cfg):
            if action == "groq_model":
                ids = list(GROQ_MODEL_IDS)
                current = cfg.get("groq_model", DEFAULT_GROQ_MODEL)
                index = ids.index(current) if current in ids else 0
                index = (index + (1 if ch == curses.KEY_RIGHT else -1)) % len(ids)
                cfg["groq_model"] = ids[index]
                appconfig.save_config(cfg)
                return f"Groq model: {groq_model_name(ids[index])} (free-tier capped)"
            return None

        def groq_enter(action, cfg):
            if action == "__back__":
                return "__back__"
            if action == "groq_api_key":
                value = prompt_text(
                    stdscr,
                    f"Groq API key ({'currently set' if cfg.get('groq_api_key') else 'not set'}):",
                    mask=True,
                )
                if value is not None and value.strip():
                    cfg["groq_api_key"] = value.strip()
                    appconfig.save_config(cfg)
                    return "Groq API key saved"
                if value is not None:
                    return "Groq API key unchanged"
                return None
            if action == "groq_model":
                ids = list(GROQ_MODEL_IDS)
                current = cfg.get("groq_model", DEFAULT_GROQ_MODEL)
                index = ids.index(current) if current in ids else 0
                index = (index + 1) % len(ids)
                cfg["groq_model"] = ids[index]
                appconfig.save_config(cfg)
                return f"Groq model: {groq_model_name(ids[index])} (free-tier capped)"
            if action == "groq_caps":
                return (
                    f"Groq free tier: {GROQ_FREE_RPM} RPM, {GROQ_FREE_RPD} requests/day, "
                    f"{GROQ_FREE_TPM:,} tokens/min, {GROQ_FREE_TPD:,} tokens/day"
                )
            return None

        # --- Meta image category ---
        def meta_items(cfg):
            return [
                (f"Meta API key: {'Set' if cfg.get('meta_api_key') else 'Not set'}", "meta_api_key"),
                (f"Meta image model: {meta_model_name(cfg.get('meta_model', DEFAULT_META_MODEL))}", "meta_model"),
                (f"Illustrated Adventure: 1 image/turn ({META_IMAGE_COST_NOTE})", "meta_info"),
                ("Back", "__back__"),
            ]

        def meta_cycle(ch, action, cfg):
            if action == "meta_model":
                ids = list(META_MODEL_IDS)
                current = cfg.get("meta_model", DEFAULT_META_MODEL)
                index = ids.index(current) if current in ids else 0
                index = (index + (1 if ch == curses.KEY_RIGHT else -1)) % len(ids)
                cfg["meta_model"] = ids[index]
                appconfig.save_config(cfg)
                return f"Meta image model: {meta_model_name(ids[index])}"
            return None

        def meta_enter(action, cfg):
            if action == "__back__":
                return "__back__"
            if action == "meta_api_key":
                value = prompt_text(
                    stdscr,
                    f"Meta API key ({'currently set' if cfg.get('meta_api_key') else 'not set'}):",
                    mask=True,
                )
                if value is not None and value.strip():
                    cfg["meta_api_key"] = value.strip()
                    appconfig.save_config(cfg)
                    return "Meta API key saved"
                if value is not None:
                    return "Meta API key unchanged"
                return None
            if action == "meta_model":
                ids = list(META_MODEL_IDS)
                current = cfg.get("meta_model", DEFAULT_META_MODEL)
                index = ids.index(current) if current in ids else 0
                index = (index + 1) % len(ids)
                cfg["meta_model"] = ids[index]
                appconfig.save_config(cfg)
                return f"Meta image model: {meta_model_name(ids[index])}"
            if action == "meta_info":
                return (
                    f"Meta images: {META_IMAGE_COST_NOTE}, one generated image per gameplay turn"
                )
            return None

        # --- Tetris category ---
        def tetris_items(cfg):
            return [
                ("Tetris controls (Enter: remap)", "tetris_keys"),
                ("Back", "__back__"),
            ]

        def tetris_enter(action, cfg):
            if action == "__back__":
                return "__back__"
            if action == "tetris_keys":
                message = remap_tetris_keys(stdscr, cfg) or "Tetris controls closed"
                curses.curs_set(0)
                stdscr.keypad(True)
                return message
            return None

        # --- Main menu ---
        def main_items(cfg):
            return [
                (f"Screensaver — {SAVERS[cfg['screensaver']]['name']}", "cat_screensaver"),
                ("Preview screensaver now", "preview"),
                (f"Chat provider: {appconfig.chat_provider_label(cfg.get('chat_provider'))}", "chat_provider"),
                ("DeepSeek", "cat_deepseek"),
                ("Groq", "cat_groq"),
                ("Meta", "cat_meta"),
                ("Tetris", "cat_tetris"),
                ("Status", "status"),
                ("Quit", "quit"),
            ]

        def main_cycle(ch, action, cfg):
            if action == "chat_provider":
                providers = list(appconfig.CHAT_PROVIDERS)
                current = cfg.get("chat_provider", "deepseek")
                index = providers.index(current) if current in providers else 0
                index = (index + (1 if ch == curses.KEY_RIGHT else -1)) % len(providers)
                provider = providers[index]
                cfg["chat_provider"] = provider
                appconfig.save_config(cfg)
                return f"Chat provider set to {appconfig.chat_provider_label(provider)}"
            return None

        def main_enter(action, cfg):
            if action == "preview":
                return preview_current_saver(stdscr, cfg)
            if action == "chat_provider":
                providers = list(appconfig.CHAT_PROVIDERS)
                current = cfg.get("chat_provider", "deepseek")
                index = providers.index(current) if current in providers else 0
                provider = providers[(index + 1) % len(providers)]
                cfg["chat_provider"] = provider
                appconfig.save_config(cfg)
                return f"Chat provider set to {appconfig.chat_provider_label(provider)}"
            if action == "cat_screensaver":
                result = menu_loop(
                    " Screensaver ",
                    screensaver_items,
                    screensaver_cycle,
                    screensaver_enter,
                )
                return "__quit__" if result == "__quit__" else None
            if action == "cat_deepseek":
                result = menu_loop(
                    " DeepSeek ",
                    deepseek_items,
                    deepseek_cycle,
                    deepseek_enter,
                )
                return "__quit__" if result == "__quit__" else None
            if action == "cat_groq":
                result = menu_loop(
                    " Groq ",
                    groq_items,
                    groq_cycle,
                    groq_enter,
                )
                return "__quit__" if result == "__quit__" else None
            if action == "cat_meta":
                result = menu_loop(
                    " Meta Images ",
                    meta_items,
                    meta_cycle,
                    meta_enter,
                )
                return "__quit__" if result == "__quit__" else None
            if action == "cat_tetris":
                result = menu_loop(
                    " Tetris ",
                    tetris_items,
                    lambda ch, action, cfg: None,
                    tetris_enter,
                )
                return "__quit__" if result == "__quit__" else None
            if action == "status":
                show_status(cfg)
                return None
            if action == "quit":
                return "__quit__"
            return None

        menu_loop(
            " System Screensaver ",
            main_items,
            main_cycle,
            main_enter,
        )

    try:
        curses.wrapper(_main)
    except KeyboardInterrupt:
        pass
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def cmd_boot(args) -> int:
    if args.state in ("on", "off"):
        enabled = args.state == "on"
        appconfig.set_autostart(enabled)
        cfg = appconfig.load_config()
        cfg["run_on_boot"] = enabled
        appconfig.save_config(cfg)
        print(f"Run on boot: {'On' if enabled else 'Off'}")
        if enabled and not daemon_running():
            print("It will start automatically at next login; run 'system-screensaver start' to start now.")
    else:
        print(f"Run on boot: {'On' if appconfig.autostart_enabled() else 'Off'}")
    return 0


def cmd_timeout(args) -> int:
    cfg = appconfig.load_config()
    if args.value is None:
        print(f"Timeout: {appconfig.format_timeout(cfg['timeout_seconds'])} ({cfg['timeout_seconds']}s)")
        return 0
    try:
        seconds = appconfig.parse_timeout(args.value)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    cfg["timeout_seconds"] = seconds
    appconfig.save_config(cfg)
    print(f"Timeout set to {appconfig.format_timeout(seconds)} ({seconds}s)")
    return 0


def cmd_holidays(args) -> int:
    cfg = appconfig.load_config()
    action = args.action or "list"
    if action == "list":
        dates = cfg.get("deepseek_holidays", [])
        if not dates:
            print("No DeepSeek holidays configured. Run 'system-screensaver holidays update'.")
            return 0
        print(f"DeepSeek holidays ({len(dates)} dates, always off-peak):")
        for d in dates:
            print(f"  {d}")
        return 0
    if action == "update":
        added, total, errors = refresh_holidays(cfg)
        appconfig.save_config(cfg)
        print(f"Holidays updated: {total} dates (+{added} new)")
        for err in errors:
            print(f"  skipped {err}", file=sys.stderr)
        return 0 if total or not errors else 1
    if action == "clear":
        cfg["deepseek_holidays"] = []
        appconfig.save_config(cfg)
        print("DeepSeek holidays cleared.")
        return 0
    if action in ("add", "remove"):
        if not args.date:
            print(f"Usage: system-screensaver holidays {action} YYYY-MM-DD", file=sys.stderr)
            return 2
        dates = set(cfg.get("deepseek_holidays", []))
        if action == "add":
            normalized = appconfig.normalize_holidays([args.date])
            if not normalized:
                print(f"Invalid date {args.date!r}; use YYYY-MM-DD", file=sys.stderr)
                return 2
            dates.add(normalized[0])
            print(f"Added holiday {normalized[0]}")
        else:
            if args.date not in dates:
                print(f"{args.date} is not in the holiday list", file=sys.stderr)
                return 1
            dates.discard(args.date)
            print(f"Removed holiday {args.date}")
        cfg["deepseek_holidays"] = appconfig.normalize_holidays(list(dates))
        appconfig.save_config(cfg)
        return 0
    return 2


def cmd_saver(args) -> int:
    cfg = appconfig.load_config()
    if args.name == "list":
        for name, info in SAVERS.items():
            mark = "*" if name == cfg["screensaver"] else " "
            print(f"{mark} {name:<16} {info['name']} — {info['description']}")
        return 0
    if args.name is None:
        print(cfg["screensaver"])
        return 0
    if args.name not in SAVERS:
        print(f"Unknown screensaver {args.name!r}. Options: {', '.join(SAVERS)}", file=sys.stderr)
        return 2
    cfg["screensaver"] = args.name
    appconfig.save_config(cfg)
    print(f"Screensaver set to {SAVERS[args.name]['name']} ({args.name})")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="system-screensaver",
        description="Idle screensaver for the HDMI desktop.",
    )
    sub = parser.add_subparsers(dest="command")

    p_settings = sub.add_parser("settings", help="open the interactive settings menu")
    p_settings.set_defaults(func=lambda a: interactive_settings())

    p_status = sub.add_parser("status", help="show current status")
    p_status.set_defaults(func=lambda a: (print_status(), 0)[1])

    p_timeout = sub.add_parser("timeout", help="show or set the idle timeout")
    p_timeout.add_argument("value", nargs="?", help="e.g. 10, 10m, 90s")
    p_timeout.set_defaults(func=cmd_timeout)

    p_boot = sub.add_parser("boot", help="show or change run-on-boot")
    p_boot.add_argument("state", nargs="?", choices=("on", "off"))
    p_boot.set_defaults(func=cmd_boot)

    p_saver = sub.add_parser("saver", help="show, list, or choose the screensaver design")
    p_saver.add_argument("name", nargs="?", help="saver name, or 'list'")
    p_saver.set_defaults(func=cmd_saver)

    p_holidays = sub.add_parser("holidays", help="manage DeepSeek (Chinese) public holidays")
    p_holidays.add_argument(
        "action", nargs="?", choices=("list", "update", "add", "remove", "clear"), default="list"
    )
    p_holidays.add_argument("date", nargs="?", help="YYYY-MM-DD for add/remove")
    p_holidays.set_defaults(func=cmd_holidays)

    p_preview = sub.add_parser("preview", help="run the screensaver now for testing")
    p_preview.add_argument("name", nargs="?")
    p_preview.set_defaults(func=lambda a: run_preview(a.name))

    p_workspace = sub.add_parser(
        "workspace", help="open the DeepSeek coding workspace on demand"
    )
    p_workspace.add_argument("path", nargs="?", help="optional start folder")
    p_workspace.set_defaults(func=lambda a: run_workspace(a.path))

    p_start = sub.add_parser("start", help="start the idle daemon now")
    p_start.set_defaults(func=lambda a: (start_daemon(), 0)[1])

    p_stop = sub.add_parser("stop", help="stop the idle daemon")
    p_stop.set_defaults(func=lambda a: (stop_daemon(), 0)[1])

    p_restart = sub.add_parser("restart", help="restart the idle daemon")
    p_restart.set_defaults(
        func=lambda a: (stop_daemon(quiet=True), start_daemon(), 0)[2]
    )

    args = parser.parse_args()
    if args.command is None:
        print_status()
        print("\nRun 'system-screensaver settings' for the menu, or '--help'.")
        return 0
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
