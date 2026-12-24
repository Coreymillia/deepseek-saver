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
            bg = pygame.Surface((label.get_width() + 12, label.get_height() + 6), pygame.SRCALPHA)
            bg.fill((0, 0, 0, 140))
            x = self.width - margin - bg.get_width()
            if self.show_dot:
                x -= (dot_radius * 2 + 8)
            y = margin
            x = max(0, x)
            screen.blit(bg, (x, y))
            screen.blit(label, (x + 6, y + 3))
