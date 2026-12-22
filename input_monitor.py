#!/usr/bin/env python3
"""Lightweight physical-input activity monitor using Linux evdev directly."""

from __future__ import annotations

import glob
import os
import select
import struct
import time
from pathlib import Path

# struct input_event on 64-bit Linux: timeval (long, long) + u16 type + u16 code + s32 value
EVENT_STRUCT = struct.Struct("@llHHi")
EVENT_SIZE = EVENT_STRUCT.size

EV_SYN = 0
EV_KEY = 1
EV_REL = 2
EV_ABS = 3

# Device names that are not user input and should be ignored.
IGNORED_NAME_PARTS = ("pwr_button", "vc4-hdmi", "HDMI Jack")


class InputMonitor:
    """Watches /dev/input/event* for keyboard/mouse activity without consuming events."""

    def __init__(self) -> None:
        self._fds: dict[int, str] = {}
        self._ignored: set[str] = set()

    @staticmethod
    def _device_name(path: str) -> str:
        event = Path(path).name
        try:
            return (Path("/sys/class/input") / event / "device" / "name").read_text(
                encoding="utf-8", errors="replace"
            ).strip()
        except OSError:
            return ""

    def rescan(self) -> None:
        paths = set(glob.glob("/dev/input/event*"))

        # Drop devices that disappeared.
        for fd, path in list(self._fds.items()):
            if path not in paths:
                self._close_fd(fd)

        open_paths = set(self._fds.values())
        for path in sorted(paths - open_paths):
            name = self._device_name(path)
            if any(part.lower() in name.lower() for part in IGNORED_NAME_PARTS):
                self._ignored.add(path)
                continue
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                # Likely not readable by this user; skip.
                continue
            self._fds[fd] = path

    def _close_fd(self, fd: int) -> None:
        self._fds.pop(fd, None)
        try:
            os.close(fd)
        except OSError:
            pass

    def wait(self, timeout: float) -> bool:
        """Wait up to timeout seconds. Return True if physical input activity occurred."""
        if not self._fds:
            time.sleep(max(0.0, min(timeout, 1.0)))
            return False

        try:
            ready, _, _ = select.select(list(self._fds.keys()), [], [], timeout)
        except (OSError, ValueError):
            # A descriptor went bad; rescan on next loop.
            for fd in list(self._fds.keys()):
                self._close_fd(fd)
            return False

        activity = False
        for fd in ready:
            try:
                data = os.read(fd, EVENT_SIZE * 64)
            except BlockingIOError:
                continue
            except OSError:
                self._close_fd(fd)
                continue

            if not data:
                self._close_fd(fd)
                continue

            for offset in range(0, len(data) - EVENT_SIZE + 1, EVENT_SIZE):
                _sec, _usec, ev_type, _code, value = EVENT_STRUCT.unpack_from(data, offset)
                if ev_type == EV_KEY and value == 1:
                    activity = True
                elif ev_type in (EV_REL, EV_ABS) and value != 0:
                    activity = True

        return activity

    def close(self) -> None:
        for fd in list(self._fds.keys()):
            self._close_fd(fd)
