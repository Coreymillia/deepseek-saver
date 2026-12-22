#!/usr/bin/env python3
"""Command-line control and settings menu for SystemScreensavers."""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import config as appconfig  # noqa: E402
from savers import SAVERS  # noqa: E402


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

    def draw_menu(stdscr, items, selected, message):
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

        title = " System Screensaver "
        safe_add(0, max(0, (w - len(title)) // 2), title, curses.A_BOLD)
        safe_add(1, 2, "─" * max(0, w - 4), curses.A_DIM)

        status = f"Daemon: {'running PID ' + str(pid) if pid else 'stopped'}    " \
                 f"Boot: {'on' if appconfig.autostart_enabled() else 'off'}"
        safe_add(2, 2, status, curses.A_DIM)

        start_y = 4
        for index, (label, _action) in enumerate(items):
            attr = curses.A_REVERSE if index == selected else curses.A_NORMAL
            safe_add(start_y + index, 2, f" {label}".ljust(max(4, w - 5)), attr)

        footer_y = h - 3
        safe_add(footer_y, 2, "─" * max(0, w - 4), curses.A_DIM)
        safe_add(footer_y + 1, 2, "↑/↓ or j/k: select   Enter: change/run   ←/→: adjust/cycle   q: quit", curses.A_DIM)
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

    def choose_saver(stdscr, current: str) -> str | None:
        names = list(SAVERS.keys())
        selected = names.index(current) if current in names else 0
        while True:
            stdscr.erase()
            h, w = stdscr.getmaxyx()
            title = " Choose Screensaver "
            try:
                stdscr.addnstr(0, max(0, (w - len(title)) // 2), title, w - 1, curses.A_BOLD)
                stdscr.addnstr(2, 2, "↑/↓ select   Enter choose   Esc cancel", w - 3, curses.A_DIM)
            except curses.error:
                pass
            for i, name in enumerate(names):
                info = SAVERS[name]
                line = f" {info['name']} — {info['description']}"
                attr = curses.A_REVERSE if i == selected else curses.A_NORMAL
                try:
                    stdscr.addnstr(4 + i, 2, line.ljust(max(4, w - 5)), w - 4, attr)
                except curses.error:
                    pass
            stdscr.refresh()
            ch = stdscr.get_wch()
            if ch == curses.KEY_UP or ch == "k":
                selected = (selected - 1) % len(names)
            elif ch == curses.KEY_DOWN or ch == "j":
                selected = (selected + 1) % len(names)
            elif ch in ("\n", "\r", curses.KEY_ENTER):
                return names[selected]
            elif ch in ("\x1b", "q"):
                return None

    def _main(stdscr):
        curses.curs_set(0)
        stdscr.keypad(True)
        selected = 0
        message = ""
        while True:
            cfg = appconfig.load_config()
            items = [
                (f"Timeout: {appconfig.format_timeout(cfg['timeout_seconds'])}", "timeout"),
                (f"Screensaver: {SAVERS[cfg['screensaver']]['name']}", "saver"),
                (f"Run on boot: {'On' if appconfig.autostart_enabled() else 'Off'}", "boot"),
                ("Preview now", "preview"),
                ("Status", "status"),
                ("Quit", "quit"),
            ]
            draw_menu(stdscr, items, selected, message)
            message = ""
            try:
                ch = stdscr.get_wch()
            except curses.error:
                continue
            except KeyboardInterrupt:
                return

            action = items[selected][1]
            if ch == curses.KEY_UP or ch == "k":
                selected = (selected - 1) % len(items)
            elif ch == curses.KEY_DOWN or ch == "j":
                selected = (selected + 1) % len(items)
            elif ch in ("q", "Q"):
                return
            elif ch == curses.KEY_LEFT or ch == curses.KEY_RIGHT:
                if action == "timeout":
                    minutes = max(1, round(cfg["timeout_seconds"] / 60))
                    minutes += 1 if ch == curses.KEY_RIGHT else -1
                    minutes = max(1, minutes)
                    cfg["timeout_seconds"] = minutes * 60
                    appconfig.save_config(cfg)
                    message = f"Timeout set to {appconfig.format_timeout(cfg['timeout_seconds'])}"
                elif action == "saver":
                    names = list(SAVERS.keys())
                    current = cfg["screensaver"]
                    index = names.index(current) if current in names else 0
                    index = (index + (1 if ch == curses.KEY_RIGHT else -1)) % len(names)
                    name = names[index]
                    cfg["screensaver"] = name
                    appconfig.save_config(cfg)
                    message = f"Screensaver set to {SAVERS[name]['name']}"
            elif ch in ("\n", "\r", curses.KEY_ENTER):
                if action == "quit":
                    return
                if action == "timeout":
                    current_minutes = max(1, round(cfg["timeout_seconds"] / 60))
                    value = prompt_number(
                        stdscr, f"Timeout in minutes [{current_minutes}]:", current_minutes
                    )
                    if value is not None:
                        cfg["timeout_seconds"] = value * 60
                        appconfig.save_config(cfg)
                        message = f"Timeout set to {appconfig.format_timeout(cfg['timeout_seconds'])}"
                elif action == "saver":
                    name = choose_saver(stdscr, cfg["screensaver"])
                    if name:
                        cfg["screensaver"] = name
                        appconfig.save_config(cfg)
                        message = f"Screensaver set to {SAVERS[name]['name']}"
                elif action == "boot":
                    enabled = not appconfig.autostart_enabled()
                    appconfig.set_autostart(enabled)
                    cfg["run_on_boot"] = enabled
                    appconfig.save_config(cfg)
                    if enabled:
                        message = "Run on boot enabled (also starts on next login)"
                    else:
                        message = "Run on boot disabled (current daemon still running)"
                elif action == "preview":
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
                elif action == "status":
                    stdscr.erase()
                    h, w = stdscr.getmaxyx()
                    lines = [
                        " System Screensaver Status",
                        " " + "─" * max(0, w - 4),
                        f" Timeout:        {appconfig.format_timeout(cfg['timeout_seconds'])}",
                        f" Screensaver:    {SAVERS[cfg['screensaver']]['name']} ({cfg['screensaver']})",
                        f" Run on boot:    {'On' if appconfig.autostart_enabled() else 'Off'}",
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
                    for i, line in enumerate(lines[:h - 1]):
                        try:
                            stdscr.addnstr(i, 0, line, w - 1)
                        except curses.error:
                            pass
                    stdscr.refresh()
                    stdscr.nodelay(False)
                    stdscr.get_wch()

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

    p_preview = sub.add_parser("preview", help="run the screensaver now for testing")
    p_preview.add_argument("name", nargs="?")
    p_preview.set_defaults(func=lambda a: run_preview(a.name))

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
