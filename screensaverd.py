#!/usr/bin/env python3
"""Idle daemon: shows the HDMI screensaver after a configurable period of inactivity."""

from __future__ import annotations

import argparse
import fcntl
import glob
import json
import logging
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
from input_monitor import InputMonitor  # noqa: E402

logger = logging.getLogger("system-screensaver")


def _setup_logging(verbose: bool = False) -> None:
    appconfig.ensure_state_dir()
    handlers: list[logging.Handler] = []

    try:
        if appconfig.LOG_PATH.exists() and appconfig.LOG_PATH.stat().st_size > 2 * 1024 * 1024:
            appconfig.LOG_PATH.write_text("", encoding="utf-8")
    except OSError:
        pass

    try:
        handlers.append(logging.FileHandler(appconfig.LOG_PATH, encoding="utf-8"))
    except OSError:
        pass
    if verbose or sys.stderr.isatty():
        handlers.append(logging.StreamHandler(sys.stderr))

    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=handlers or [logging.NullHandler()],
    )


def _display_environment() -> dict:
    """Build an environment that can reach the active Wayland/X display."""
    env = os.environ.copy()
    uid = os.getuid()
    runtime = Path(f"/run/user/{uid}")

    if not env.get("XDG_RUNTIME_DIR") and runtime.exists():
        env["XDG_RUNTIME_DIR"] = str(runtime)
    if not env.get("WAYLAND_DISPLAY"):
        candidates = sorted(glob.glob(str(runtime / "wayland-*")))
        candidates = [p for p in candidates if not p.endswith(".lock")]
        if candidates:
            env["WAYLAND_DISPLAY"] = Path(candidates[0]).name
    if env.get("WAYLAND_DISPLAY"):
        env.setdefault("SDL_VIDEODRIVER", "wayland")
    return env


class ScreensaverDaemon:
    def __init__(self, verbose: bool = False) -> None:
        self.verbose = verbose
        self.running = True
        self.proc: subprocess.Popen | None = None
        self.proc_interactive = False
        self.lock_fp = None
        self.monitor = InputMonitor()
        self.log_file = None

    def acquire_lock(self) -> bool:
        appconfig.ensure_runtime_dir()
        self.lock_fp = open(appconfig.PID_PATH, "w", encoding="utf-8")
        try:
            fcntl.flock(self.lock_fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.lock_fp.close()
            self.lock_fp = None
            return False
        self.lock_fp.write(str(os.getpid()))
        self.lock_fp.flush()
        return True

    def release_lock(self) -> None:
        if self.lock_fp is not None:
            try:
                fcntl.flock(self.lock_fp.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                self.lock_fp.close()
            except OSError:
                pass
            self.lock_fp = None
        try:
            if appconfig.PID_PATH.exists():
                if appconfig.PID_PATH.read_text(encoding="utf-8").strip() == str(os.getpid()):
                    appconfig.PID_PATH.unlink()
        except OSError:
            pass

    def write_state(self, active: bool, saver: str | None = None) -> None:
        try:
            appconfig.ensure_runtime_dir()
            state = {
                "daemon_pid": os.getpid(),
                "screensaver_active": active,
                "saver": saver,
                "updated": time.time(),
            }
            tmp = appconfig.STATE_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(state), encoding="utf-8")
            tmp.replace(appconfig.STATE_PATH)
        except OSError:
            pass

    def launch_screensaver(self, saver_name: str) -> None:
        if self.proc is not None:
            return
        appconfig.ensure_state_dir()
        if self.log_file is None:
            try:
                self.log_file = open(appconfig.LOG_PATH, "a", encoding="utf-8")
            except OSError:
                self.log_file = subprocess.DEVNULL

        env = _display_environment()
        cmd = [sys.executable, str(appconfig.SCREENSAVER_SCRIPT), "--saver", saver_name]
        try:
            self.proc = subprocess.Popen(
                cmd,
                cwd=str(PROJECT_DIR),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=self.log_file,
                stderr=self.log_file,
            )
            self.proc_interactive = appconfig.is_interactive_saver(saver_name)
            logger.info("Started screensaver %s (pid %s)", saver_name, self.proc.pid)
            self.write_state(True, saver_name)
        except Exception:
            logger.exception("Failed to start screensaver")
            self.proc = None
            self.proc_interactive = False
            self.write_state(False)

    def stop_screensaver(self) -> None:
        proc = self.proc
        self.proc = None
        self.proc_interactive = False
        if proc is not None and proc.poll() is None:
            logger.info("Stopping screensaver (pid %s)", proc.pid)
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
            except Exception:
                pass
        self.write_state(False)

    def _load_config_watched(self, last_mtime: float | None) -> tuple[dict, float | None]:
        try:
            mtime = appconfig.CONFIG_PATH.stat().st_mtime
        except OSError:
            mtime = None
        if mtime != last_mtime:
            cfg = appconfig.load_config()
            return cfg, mtime
        return appconfig.load_config(), last_mtime

    def run(self) -> int:
        signal.signal(signal.SIGTERM, self._on_signal)
        signal.signal(signal.SIGINT, self._on_signal)

        if not self.acquire_lock():
            logger.info("Another screensaver daemon is already running; exiting")
            return 0

        logger.info("Screensaver daemon starting (pid %s)", os.getpid())
        self.write_state(False)

        idle_since = time.monotonic()
        cfg: dict = {}
        cfg_mtime: float | None = None
        last_scan = 0.0
        last_cfg_check = 0.0

        try:
            while self.running:
                now = time.monotonic()
                if now - last_scan >= 2.0:
                    self.monitor.rescan()
                    last_scan = now
                if now - last_cfg_check >= 1.0:
                    cfg, cfg_mtime = self._load_config_watched(cfg_mtime)
                    last_cfg_check = now

                activity = self.monitor.wait(0.25)
                now = time.monotonic()

                if self.proc is not None:
                    if activity and not self.proc_interactive:
                        self.stop_screensaver()
                        idle_since = now
                    elif self.proc.poll() is not None:
                        logger.info("Screensaver exited (code %s)", self.proc.returncode)
                        self.proc = None
                        self.proc_interactive = False
                        self.write_state(False)
                        idle_since = now
                else:
                    if activity:
                        idle_since = now
                    elif now - idle_since >= cfg.get("timeout_seconds", 600):
                        self.launch_screensaver(cfg.get("screensaver", "retro_geometry"))
        finally:
            self.stop_screensaver()
            self.monitor.close()
            if self.log_file not in (None, subprocess.DEVNULL):
                try:
                    self.log_file.close()
                except Exception:
                    pass
            self.release_lock()
            try:
                appconfig.STATE_PATH.unlink()
            except OSError:
                pass
            logger.info("Screensaver daemon stopped")
        return 0

    def _on_signal(self, signum, frame) -> None:  # noqa: ARG002
        self.running = False


def main() -> int:
    parser = argparse.ArgumentParser(description="System screensaver idle daemon.")
    parser.add_argument("--verbose", action="store_true", help="log to stderr as well")
    args = parser.parse_args()
    _setup_logging(args.verbose)
    return ScreensaverDaemon(verbose=args.verbose).run()


if __name__ == "__main__":
    raise SystemExit(main())
