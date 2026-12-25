#!/usr/bin/env python3
"""Small on-screen indicators for the screensaver.

Currently provides the DeepSeek peak/off-peak indicator:
  * Peak hours: 01:00–04:00 and 06:00–10:00 UTC, Monday–Friday: red
  * All other hours (including weekends): off-peak: bright blue

Note: Chinese public holidays are also off-peak per DeepSeek's pricing page,
but those dates change yearly and are not tracked here.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timezone

PEAK_COLOR = (255, 70, 70)
OFF_PEAK_COLOR = (0, 191, 255)


def is_deepseek_peak(
    now: datetime | None = None,
    holidays: Iterable[str] | None = None,
) -> bool:
    """Return True when DeepSeek API is in peak hours (UTC).

    Peak is 01:00–04:00 and 06:00–10:00 UTC, Monday–Friday.
    Weekends and dates in ``holidays`` (ISO YYYY-MM-DD, Chinese public
    holidays) are off-peak.
    """
    now = now or datetime.now(timezone.utc)
    if now.weekday() >= 5:  # Saturday or Sunday
        return False
    if holidays and now.date().isoformat() in set(holidays):
        return False
    minutes = now.hour * 60 + now.minute
    return (60 <= minutes < 4 * 60) or (6 * 60 <= minutes < 10 * 60)


def deepseek_state(
    now: datetime | None = None,
    holidays: Iterable[str] | None = None,
) -> tuple[str, tuple[int, int, int]]:
    """Return (phase label, color) for the current UTC time."""
    now = now or datetime.now(timezone.utc)
    if is_deepseek_peak(now, holidays):
        return "peak", PEAK_COLOR
    return "off-peak", OFF_PEAK_COLOR


def format_utc_clock(now: datetime, mode: str) -> str:
    """Format UTC time for display. mode is '24h' or '12h'."""
    if mode == "12h":
        return now.strftime("%I:%M %p UTC").lstrip("0")
    return now.strftime("%H:%M UTC")


def draw_indicator_line(
    screen,
    right_x: int,
    center_y: int,
    font,
    *,
    show_dot: bool,
    clock_mode: str,
    dot_radius: int = 4,
    holidays: Iterable[str] | None = None,
    now: datetime | None = None,
    min_x: int = 0,
    gap: int = 8,
    badge: bool = False,
    off_peak_color=None,
    peak_color=None,
    halo_color=(0, 0, 0),
) -> int:
    """Draw the status dot and/or UTC clock on a single line.

    The ``[clock] [dot]`` cluster is right-aligned to end at ``right_x`` and
    vertically centered on ``center_y``. Elements that would start left of
    ``min_x`` are skipped (clock first, then the dot). Returns the left edge
    of whatever was drawn (``right_x`` when nothing fit).
    """
    try:
        import pygame
    except Exception:
        return right_x

    if not show_dot and clock_mode not in ("24h", "12h"):
        return right_x

    now = now or datetime.now(timezone.utc)
    if is_deepseek_peak(now, holidays):
        color = peak_color if peak_color is not None else PEAK_COLOR
    else:
        color = off_peak_color if off_peak_color is not None else OFF_PEAK_COLOR
    dot_radius = max(1, int(dot_radius))
    halo = dot_radius + 2
    dot_w = halo * 2

    label = None
    pad_x = pad_y = 0
    clock_w = 0
    if clock_mode in ("24h", "12h") and font is not None:
        text = format_utc_clock(now, clock_mode)
        label = font.render(text, True, color)
        if badge:
            pad_x, pad_y = 6, 3
        clock_w = label.get_width() + pad_x * 2

    dot_fits = bool(show_dot) and (right_x - dot_w >= min_x)
    clock_right = right_x - dot_w - gap if dot_fits else right_x
    clock_fits = label is not None and (clock_right - clock_w >= min_x)

    left = right_x
    if clock_fits:
        clock_x = clock_right - clock_w
        if badge:
            bg = pygame.Surface(
                (clock_w, label.get_height() + pad_y * 2), pygame.SRCALPHA
            )
            bg.fill((0, 0, 0, 140))
            screen.blit(bg, (clock_x, center_y - bg.get_height() // 2))
        screen.blit(
            label,
            (clock_x + pad_x, center_y - label.get_height() // 2),
        )
        left = clock_x
    if dot_fits:
        dot_center = (right_x - halo, center_y)
        # Halo keeps the status dot visible over the background.
        pygame.draw.circle(screen, halo_color, dot_center, halo)
        pygame.draw.circle(screen, color, dot_center, dot_radius)
        left = min(left, right_x - dot_w)
    return left


class DeepSeekOverlay:
    """Draws the optional DeepSeek dot and/or clock in the top-right corner."""

    def __init__(
        self,
        width: int,
        height: int,
        show_dot: bool,
        clock_mode: str,
        holidays: Iterable[str] | None = None,
        dot_radius: int = 4,
    ) -> None:
        self.width = width
        self.height = height
        self.show_dot = bool(show_dot)
        self.clock_mode = clock_mode if clock_mode in ("off", "24h", "12h") else "off"
        self.holidays = set(holidays or ())
        self.dot_radius = max(1, int(dot_radius))
        self._font = None
        self._font_size = max(12, round(min(width, height) * 0.032))

    def _get_font(self):
        if self._font is None:
            try:
                import pygame

                self._font = pygame.font.SysFont(
                    "dejavusansmono,monospace", self._font_size, bold=True
                )
            except Exception:
                self._font = False
        return self._font or None

    def draw(self, screen) -> None:
        if not self.show_dot and self.clock_mode == "off":
            return

        try:
            import pygame
        except Exception:
            return

        now = datetime.now(timezone.utc)
        _phase, color = deepseek_state(now, self.holidays)

        margin = max(8, round(min(self.width, self.height) * 0.025))
        dot_radius = self.dot_radius
        dot_y = margin + dot_radius
        dot_x = self.width - margin - dot_radius

        if self.show_dot:
            # Dark halo keeps the status dot visible over bright savers.
            pygame.draw.circle(screen, (0, 0, 0), (dot_x, dot_y), dot_radius + 2)
            pygame.draw.circle(screen, color, (dot_x, dot_y), dot_radius)

        if self.clock_mode != "off":
            font = self._get_font()
            if font is None:
                return
            text = format_utc_clock(now, self.clock_mode)
            label = font.render(text, True, color)
            x = self.width - margin - label.get_width()
            if self.show_dot:
                x -= (dot_radius * 2 + 8)
            y = margin
            x = max(0, x)
            screen.blit(label, (x, y))
