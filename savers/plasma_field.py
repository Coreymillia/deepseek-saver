#!/usr/bin/env python3
"""Plasma Field screensaver.

Inspired by the Waveshare plasma_field.py example, rebuilt with vectorized
NumPy math at a reduced internal resolution and scaled up with pygame.
"""

from __future__ import annotations

import math

import numpy as np
import pygame
import pygame.surfarray as surfarray


class PlasmaField:
    """Classic retro mathematical plasma field."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        # Internal resolution keeps the expensive math small; the result is
        # smoothly upscaled to the desktop resolution.
        self.low_w = 200
        self.low_h = max(2, int(round(self.low_w * height / width)))

        self.time = 0.0
        # At 30 FPS render calls, this matches the source's visual speed.
        self.time_step = 0.07
        self.render_interval = 2
        self._tick = 0
        self._has_frame = False

        self.palette = self._generate_retro_palette()

        # Use a 128-unit-tall coordinate system so patterns scale uniformly
        # with the screen instead of stretching.
        x_max = 128.0 * width / height
        xs = np.linspace(0.0, x_max, self.low_w, dtype=np.float32)[None, :]
        ys = np.linspace(0.0, 128.0, self.low_h, dtype=np.float32)[:, None]
        center_x = x_max / 2.0
        center_y = 64.0
        dx = xs - center_x
        dy = ys - center_y
        self.xs = xs
        self.ys = ys
        self.x_plus_y = xs + ys
        self.dist = np.sqrt(dx * dx + dy * dy)
        self.angle = np.arctan2(dy, dx)

        self._low_surface = pygame.Surface((self.low_w, self.low_h))
        self._output_surface = pygame.Surface((width, height))

    @staticmethod
    def _generate_retro_palette() -> np.ndarray:
        palette = []
        for i in range(256):
            t = i / 255.0
            r = int(128 + 127 * math.sin(t * math.pi * 2))
            g = int(128 + 127 * math.sin(t * math.pi * 2 + math.pi / 3))
            b = int(128 + 127 * math.sin(t * math.pi * 2 + 2 * math.pi / 3))
            if 0.2 < t < 0.4:
                r = min(255, int(r * 1.3))
                b = min(255, int(b * 1.2))
            elif 0.6 < t < 0.8:
                g = min(255, int(g * 1.3))
                b = min(255, int(b * 1.3))
            palette.append((r, g, b))
        return np.array(palette, dtype=np.uint8)

    def _render(self) -> None:
        t = self.time
        value = np.sin((self.xs + t * 30.0) / 16.0) + np.sin(
            (self.ys + t * 20.0) / 8.0
        )
        value += np.sin((self.x_plus_y + t * 25.0) / 16.0)
        value += np.sin(self.dist / 8.0 + t * 15.0)
        value += np.sin(self.angle * 3.0 + t * 10.0)

        indices = np.clip(
            ((value + 5.0) * (255.0 / 10.0)).astype(np.int32), 0, 255
        )
        rgb = self.palette[indices]
        surfarray.blit_array(
            self._low_surface, np.ascontiguousarray(rgb.transpose(1, 0, 2))
        )
        pygame.transform.smoothscale(
            self._low_surface, (self.width, self.height), self._output_surface
        )
        self._has_frame = True

    def update(self) -> None:
        # All time coefficients are multiples of 5, so 2*pi/5 is a full period.
        self.time = (self.time + self.time_step) % (math.tau / 5.0)
        self._tick += 1
        if self._tick % self.render_interval == 0:
            self._render()

    def draw(self, surface: pygame.Surface) -> None:
        if not self._has_frame:
            self._render()
        surface.blit(self._output_surface, (0, 0))
