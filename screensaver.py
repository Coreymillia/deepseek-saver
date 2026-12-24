#!/usr/bin/env python3
"""Fullscreen HDMI desktop screensaver.

Any keyboard key, mouse click, or mouse movement dismisses it.
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import time
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import config as appconfig  # noqa: E402
from overlay import DeepSeekOverlay  # noqa: E402
from savers import get_saver  # noqa: E402

_started = time.monotonic()
_running = True


def _handle_stop(signum, frame) -> None:  # noqa: ARG001
    global _running
    _running = False


def _prepare_environment() -> None:
    """Make sure SDL picks the active display server."""
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    if os.environ.get("WAYLAND_DISPLAY"):
        os.environ.setdefault("SDL_VIDEODRIVER", "wayland")
    elif os.environ.get("DISPLAY"):
        os.environ.setdefault("SDL_VIDEODRIVER", "x11")


def run(saver_name: str, workspace: str | None = None) -> int:
    _prepare_environment()

    try:
        import pygame

        pygame.init()
    except Exception as exc:  # pragma: no cover - depends on display
        print(f"Unable to initialize pygame: {exc}", file=sys.stderr)
        return 1

    global _running, _started
    _running = True
    _started = time.monotonic()

    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    screen = None
    saver = None
    try:
        try:
            sizes = pygame.display.get_desktop_sizes()
            width, height = sizes[0] if sizes else (800, 480)
        except Exception:
            width, height = 800, 480

        pygame.display.set_caption("System Screensaver")
        screen = pygame.display.set_mode((width, height), pygame.FULLSCREEN)
        pygame.mouse.set_visible(False)

        saver = get_saver(saver_name, width, height, workspace=workspace)
        interactive = bool(getattr(saver, "interactive", False))
        if interactive:
            # Interactive savers only exit via their own handler and may
            # request a hidden cursor (e.g. text-only savers).
            pygame.mouse.set_visible(bool(getattr(saver, "show_cursor", True)))
        cfg = appconfig.load_config()
        deepseek_overlay = None
        if not getattr(saver, "handles_own_overlay", False):
            deepseek_overlay = DeepSeekOverlay(
                width,
                height,
                show_dot=cfg.get("deepseek_dot", False),
                clock_mode=cfg.get("deepseek_clock", "off"),
                holidays=cfg.get("deepseek_holidays", []),
                dot_radius=cfg.get("deepseek_dot_size", 4),
            )
        clock = pygame.time.Clock()

        while _running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    _running = False
                    break
                if interactive:
                    if saver.handle_event(event):
                        _running = False
                        break
                    continue
                if event.type == pygame.KEYDOWN:
                    # Any key dismisses the screensaver.
                    _running = False
                    break
                if event.type == pygame.MOUSEBUTTONDOWN:
                    _running = False
                    break
                if event.type == pygame.MOUSEMOTION:
                    # Ignore any synthetic motion right as the window appears.
                    if event.rel != (0, 0) and time.monotonic() - _started > 0.5:
                        _running = False
                        break

            if not _running:
                break

            saver.update()
            saver.draw(screen)
            if deepseek_overlay is not None:
                deepseek_overlay.draw(screen)
            pygame.display.flip()
            clock.tick(30)
    finally:
        try:
            if saver is not None and hasattr(saver, "shutdown"):
                saver.shutdown()
        except Exception:
            pass
        try:
            if screen is not None:
                screen.fill((0, 0, 0))
                pygame.display.flip()
        except Exception:
            pass
        try:
            pygame.mouse.set_visible(True)
        except Exception:
            pass
        try:
            pygame.quit()
        except Exception:
            pass

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the HDMI desktop screensaver.")
    parser.add_argument(
        "--saver",
        default="retro_geometry",
        help="screensaver design name (default: retro_geometry)",
    )
    parser.add_argument(
        "--workspace",
        default=None,
        help="optional start folder for the DeepSeek Workspace mode",
    )
    args = parser.parse_args()
    return run(args.saver, workspace=args.workspace)


if __name__ == "__main__":
    raise SystemExit(main())
