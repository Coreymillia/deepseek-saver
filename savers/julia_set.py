#!/usr/bin/env python3
"""Julia Set screensaver.

Inspired by the Waveshare julia_set.py example, rebuilt with vectorized
NumPy escape-time math at a reduced internal resolution and scaled up with
pygame. The fractal is re-rendered every other frame to keep long-running
CPU use modest.
"""

from __future__ import annotations

import math

import numpy as np
import pygame
import pygame.surfarray as surfarray


class JuliaSet:
    """Morphing animated Julia set in psychedelic colors."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        self.low_w = 200
        self.low_h = max(2, int(round(self.low_w * height / width)))
        self.max_iter = 25

        self.time = 0.0
        self.c_real = -0.7
        self.c_imag = 0.27015
        self.color_offset = 0
        self.render_interval = 2
        self._tick = 0
        self._has_frame = False

        self.palette = self._generate_palette()

        aspect = width / height
        x_values = np.linspace(-1.7 * aspect, 1.7 * aspect, self.low_w, dtype=np.float32)
        y_values = np.linspace(-1.7, 1.7, self.low_h, dtype=np.float32)
        grid_real, grid_imag = np.meshgrid(x_values, y_values)
        self._z_real = grid_real.ravel()
        self._z_imag = grid_imag.ravel()
        self._all_indices = np.arange(self._z_real.size, dtype=np.int32)

        self._low_surface = pygame.Surface((self.low_w, self.low_h))
        self._output_surface = pygame.Surface((width, height))

    def _generate_palette(self) -> np.ndarray:
        palette = []
        for i in range(256):
            t = i / 255.0
            r = int(255 * (0.5 + 0.5 * math.cos(t * 6.28)))
            g = int(255 * (0.5 + 0.5 * math.cos(t * 6.28 + 2.09)))
            b = int(255 * (0.5 + 0.5 * math.cos(t * 6.28 + 4.18)))
            palette.append((r, g, b))
        palette.append((0, 0, 50))  # Inside-set color at index 256
        return np.array(palette, dtype=np.uint8)

    def _render(self) -> None:
        real = self._z_real.copy()
        imag = self._z_imag.copy()
        counts = np.full(real.size, self.max_iter, dtype=np.int32)
        active = self._all_indices
        c_real = np.float32(self.c_real)
        c_imag = np.float32(self.c_imag)

        for n in range(self.max_iter):
            r = real[active]
            im = imag[active]
            new_r = r * r - im * im + c_real
            new_im = 2.0 * r * im + c_imag
            magnitude = new_r * new_r + new_im * new_im
            escaped = magnitude > 4.0
            if escaped.any():
                counts[active[escaped]] = n
            keep = ~escaped
            if not keep.any():
                break
            active = active[keep]
            real[active] = new_r[keep]
            imag[active] = new_im[keep]

        counts_2d = counts.reshape(self.low_h, self.low_w)
        inside = counts_2d == self.max_iter
        indices = np.where(
            inside,
            256,
            (counts_2d * 8 + self.color_offset) & 255,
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
        self.time += 0.01
        self.c_real = -0.7 + 0.3 * math.sin(self.time * 0.2)
        self.c_imag = 0.27015 + 0.2 * math.cos(self.time * 0.28)

        self._tick += 1
        if self._tick % self.render_interval == 0:
            self.color_offset = (self.color_offset + 1) % 256
            self._render()

    def draw(self, surface: pygame.Surface) -> None:
        if not self._has_frame:
            self._render()
        surface.blit(self._output_surface, (0, 0))
