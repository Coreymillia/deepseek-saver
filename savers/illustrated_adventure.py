#!/usr/bin/env python3
"""Illustrated Adventure screensaver mode.

A standalone choose-your-own-adventure mode using the active chat provider
(DeepSeek or Groq) for the story and Meta for one generated illustration per
gameplay turn.
"""

from __future__ import annotations

import pygame

import config as appconfig
from savers.deepseek_adventure import DeepSeekAdventure
from savers.deepseek_chat_saver import DeepSeekChat


class IllustratedAdventure(DeepSeekAdventure):
    """Standalone Illustrated Adventure mode (fixed illustrated preset)."""

    interactive = True
    show_cursor = True
    FIXED_PRESET = "illustrated-adventure"
    SESSIONS_PATH = appconfig.ILLUSTRATED_ADVENTURE_SESSIONS_PATH
    GROQ_SESSIONS_PATH = appconfig.GROQ_ILLUSTRATED_ADVENTURE_SESSIONS_PATH

    def __init__(self, width: int, height: int) -> None:
        super().__init__(width, height, preset=self.FIXED_PRESET)

    def _sync_identity_from_session(self, session: dict) -> None:
        self._requested_preset = self.FIXED_PRESET
        self.persona = self._preset_identity(self.FIXED_PRESET)

    # This mode has no preset picker; it always runs Illustrated Adventure.
    def _layout_preset_button(self) -> None:
        self.preset_rect = pygame.Rect(0, 0, 0, 0)

    def _leftmost_header_button_x(self) -> int:
        return self.idle_rect.x

    def _draw_header(self, surface) -> None:
        DeepSeekChat._draw_header(self, surface)

    def handle_event(self, event) -> bool:
        if self._illustrated_confirm_open:
            return self._handle_illustrated_confirm_event(event)
        return DeepSeekChat.handle_event(self, event)

    def draw(self, surface: pygame.Surface) -> None:
        DeepSeekChat.draw(self, surface)
        if self._illustrated_confirm_open:
            self._draw_illustrated_confirm(surface)
