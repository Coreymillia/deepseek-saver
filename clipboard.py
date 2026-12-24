#!/usr/bin/env python3
"""Small clipboard helper with X11, Wayland, and SDL fallbacks."""

from __future__ import annotations

import os
import shutil
import subprocess

_GTK_CLIPBOARD: object | None = None


def _gtk_clipboard(primary: bool = False):
    """Return a GTK clipboard object (works with Wayland and X11)."""
    global _GTK_CLIPBOARD
    if _GTK_CLIPBOARD is None:
        try:
            if os.environ.get("WAYLAND_DISPLAY"):
                os.environ.setdefault("GDK_BACKEND", "wayland")
            import gi

            gi.require_version("Gdk", "3.0")
            gi.require_version("Gtk", "3.0")
            from gi.repository import Gdk, Gtk

            initialized, _argv = Gtk.init_check([])
            if not initialized:
                raise RuntimeError("GTK display not available")
            clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            primary_clip = Gtk.Clipboard.get(Gdk.SELECTION_PRIMARY)
            _GTK_CLIPBOARD = (Gdk, Gtk, clip, primary_clip)
        except Exception:
            _GTK_CLIPBOARD = False
    if not _GTK_CLIPBOARD:
        return None
    _gdk, _gtk, clip, primary_clip = _GTK_CLIPBOARD
    return primary_clip if primary else clip


def _gtk_read(primary: bool = False) -> str | None:
    clip = _gtk_clipboard(primary)
    if clip is None:
        return None
    try:
        text = clip.wait_for_text()
        if text:
            return text
    except Exception:
        pass
    return None


def _gtk_write(text: str) -> bool:
    clip = _gtk_clipboard(False)
    if clip is None or not _GTK_CLIPBOARD:
        return False
    try:
        _gdk, Gtk, _clip, _primary = _GTK_CLIPBOARD
        clip.set_text(text, -1)
        clip.store()
        try:
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
        except Exception:
            pass
        return True
    except Exception:
        return False


def _run(cmd: list[str], input_text: str | None = None, timeout: float = 2.0):
    if shutil.which(cmd[0]) is None:
        return None
    try:
        result = subprocess.run(
            cmd,
            input=input_text,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except Exception:
        return None
    if result.returncode == 0:
        return result.stdout
    return None


def _pygame_scrap_read() -> str | None:
    try:
        import pygame

        if hasattr(pygame, "scrap"):
            try:
                if hasattr(pygame.scrap, "get_init") and not pygame.scrap.get_init():
                    pygame.scrap.init()
            except Exception:
                try:
                    pygame.scrap.init()
                except Exception:
                    pass
            data = pygame.scrap.get(pygame.SCRAP_TEXT)
            if data:
                if isinstance(data, bytes):
                    text = data.decode("utf-8", "replace").rstrip("\x00")
                else:
                    text = str(data).rstrip("\x00")
                if text:
                    return text
    except Exception:
        pass
    return None


def _pygame_scrap_write(text: str) -> bool:
    try:
        import pygame

        if not hasattr(pygame, "scrap"):
            return False
        try:
            if hasattr(pygame.scrap, "get_init") and not pygame.scrap.get_init():
                pygame.scrap.init()
        except Exception:
            pass
        try:
            pygame.scrap.put(pygame.SCRAP_TEXT, text.encode("utf-8"))
            return True
        except Exception:
            pass
    except Exception:
        pass
    return False


def read_clipboard(primary: bool = False) -> str | None:
    """Return clipboard text (or X11 primary selection when primary=True)."""
    candidates = []
    if primary:
        candidates.extend(
            [
                ["wl-paste", "--primary", "--no-newline"],
                ["xclip", "-selection", "primary", "-o"],
                ["xsel", "--primary", "--output"],
            ]
        )
    candidates.extend(
        [
            ["wl-paste", "--no-newline"],
            ["xclip", "-selection", "clipboard", "-o"],
            ["xsel", "--clipboard", "--output"],
        ]
    )
    for cmd in candidates:
        out = _run(cmd)
        if out:
            return out
    text = _gtk_read(primary)
    if text:
        return text
    return _pygame_scrap_read()


def write_clipboard(text: str) -> bool:
    """Place text on the system clipboard."""
    if not text:
        return False
    candidates = [
        ["wl-copy"],
        ["xclip", "-selection", "clipboard", "-i"],
        ["xsel", "--clipboard", "--input"],
    ]
    ok = False
    for cmd in candidates:
        if shutil.which(cmd[0]) is None:
            continue
        try:
            result = subprocess.run(
                cmd,
                input=text,
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            if result.returncode == 0:
                ok = True
                break
        except Exception:
            continue
    if os.environ.get("WAYLAND_DISPLAY"):
        if _gtk_write(text):
            ok = True
    if not ok:
        ok = _pygame_scrap_write(text)
    return ok
