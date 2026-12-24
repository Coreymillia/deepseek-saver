#!/usr/bin/env python3
"""Shared helpers for the fireworks screensavers."""

from __future__ import annotations

import math
import random

import pygame

FIREWORK_PALETTE = [
    (255, 72, 72),     # red
    (255, 150, 64),    # orange
    (255, 224, 96),    # gold
    (132, 255, 112),   # green
    (92, 236, 255),    # cyan
    (110, 156, 255),   # blue
    (190, 124, 255),   # violet
    (255, 124, 214),   # pink
    (255, 255, 255),   # white
]

WARM_PALETTE = [
    (255, 236, 150),
    (255, 206, 104),
    (255, 172, 74),
    (255, 132, 64),
    (255, 244, 214),
]

LIQUID_PALETTE = [
    (255, 92, 128),    # rose
    (255, 148, 72),    # tangerine
    (255, 214, 96),    # honey
    (116, 240, 148),   # mint
    (84, 224, 236),    # aqua
    (104, 156, 255),   # blue
    (176, 116, 255),   # violet
    (255, 116, 224),   # magenta
]

STAR_COLOR = (220, 230, 255)


def make_gradient(width: int, height: int, top, bottom, bands: int = 36) -> pygame.Surface:
    """Build a vertical gradient background."""
    bg = pygame.Surface((width, height))
    for band in range(bands):
        t = band / max(1, bands - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        y0 = band * height // bands
        y1 = (band + 1) * height // bands
        pygame.draw.rect(bg, color, pygame.Rect(0, y0, width, y1 - y0))
    return bg


def make_stars(width: int, height: int, count: int, y_max: float, scale: float = 1.0) -> list[dict]:
    """Create a field of twinkling stars in the upper part of the scene."""
    return [
        {
            "x": random.uniform(0, max(1.0, width - 1)),
            "y": random.uniform(0, max(1.0, y_max)),
            "size": max(1, int(round(random.choice((1, 1, 1, 2)) * scale))),
            "phase": random.uniform(0, math.tau),
            "speed": random.uniform(0.03, 0.10),
            "base": random.uniform(0.4, 1.0),
        }
        for _ in range(count)
    ]


def draw_stars(target: pygame.Surface, stars: list[dict], frame: int) -> None:
    """Draw twinkling stars onto an RGB surface."""
    width, height = target.get_size()
    for star in stars:
        twinkle = 0.68 + 0.32 * math.sin(star["phase"] + frame * star["speed"])
        b = max(0.0, min(1.0, star["base"] * twinkle))
        if b <= 0.05:
            continue
        color = (
            int(STAR_COLOR[0] * b),
            int(STAR_COLOR[1] * b),
            int(STAR_COLOR[2] * b),
        )
        sx = int(star["x"])
        sy = int(star["y"])
        if not (0 <= sx < width - 1 and 0 <= sy < height - star["size"]):
            continue
        pygame.draw.rect(target, color, (sx, sy, star["size"], star["size"]))


class GlowCache:
    """Caches additive radial-glow sprites for fast fireworks rendering."""

    def __init__(self) -> None:
        self._cache: dict[tuple, pygame.Surface] = {}
        self._scaled_cache: dict[tuple, pygame.Surface] = {}
        self._flat_cache: dict[tuple, pygame.Surface] = {}
        self._ring_cache: dict[tuple, pygame.Surface] = {}
        self._level_count = 6
        self._max_radius = 28

    @staticmethod
    def _make(color, radius: int, brightness: float) -> pygame.Surface:
        size = radius * 2
        surf = pygame.Surface((size, size))
        surf.fill((0, 0, 0))
        cr, cg, cb = color
        for rr in range(radius, 0, -1):
            t = (radius - rr + 1) / radius
            falloff = t ** 1.8
            intensity = falloff * brightness
            hot = (t ** 5) * 0.30 * brightness
            col = (
                min(255, int(cr * intensity + 255 * hot)),
                min(255, int(cg * intensity + 255 * hot)),
                min(255, int(cb * intensity + 255 * hot)),
            )
            pygame.draw.circle(surf, col, (radius, radius), rr)
        return surf

    def _base(self, color, radius: int, level: int) -> pygame.Surface:
        key = (color, radius, level)
        surf = self._cache.get(key)
        if surf is None:
            surf = self._make(color, radius, level / self._level_count)
            self._cache[key] = surf
        return surf

    def draw(
        self,
        target: pygame.Surface,
        color,
        radius: float,
        x: float,
        y: float,
        brightness: float = 1.0,
        additive: bool = True,
    ) -> None:
        if radius < 1.0 or brightness <= 0.04:
            return
        level = int(brightness * 6.0 + 0.5)
        if level < 1:
            level = 1
        elif level > 6:
            level = 6
        r = int(radius + 0.5)
        if r < 2:
            r = 2
        if r <= self._max_radius:
            key = (color, r, level)
            surf = self._cache.get(key)
            if surf is None:
                surf = self._make(color, r, level / 6.0)
                self._cache[key] = surf
        else:
            base = self._base(color, self._max_radius, level)
            skey = (color, level, r)
            surf = self._scaled_cache.get(skey)
            if surf is None:
                surf = pygame.transform.smoothscale(base, (r * 2, r * 2))
                if len(self._scaled_cache) > 256:
                    self._scaled_cache.clear()
                self._scaled_cache[skey] = surf
        half = surf.get_width() >> 1
        target.blit(
            surf,
            (int(x) - half, int(y) - half),
            special_flags=pygame.BLEND_RGB_ADD if additive else 0,
        )

    def draw_flat(
        self,
        target: pygame.Surface,
        color,
        rx: float,
        ry: float,
        x: float,
        y: float,
        brightness: float = 1.0,
    ) -> None:
        """Draw a horizontally-flattened additive glow (puddles, splats)."""
        if rx < 1.0 or ry < 1.0 or brightness <= 0.04:
            return
        level = int(brightness * 6.0 + 0.5)
        if level < 1:
            level = 1
        elif level > 6:
            level = 6
        w = max(4, int(rx * 0.5 + 0.5) * 4)
        h = max(4, int(ry * 0.5 + 0.5) * 4)
        key = (color, level, w, h)
        surf = self._flat_cache.get(key)
        if surf is None:
            base = self._base(color, self._max_radius, level)
            surf = pygame.transform.smoothscale(base, (w, h))
            if len(self._flat_cache) > 768:
                self._flat_cache.clear()
            self._flat_cache[key] = surf
        target.blit(
            surf,
            (int(x) - (w >> 1), int(y) - (h >> 1)),
            special_flags=pygame.BLEND_RGB_ADD,
        )

    def draw_ring(
        self,
        target: pygame.Surface,
        color,
        rx: float,
        ry: float,
        x: float,
        y: float,
        brightness: float = 1.0,
        thickness: int = 2,
    ) -> None:
        """Draw an additive elliptical ripple ring."""
        if rx < 1.0 or ry < 1.0 or brightness <= 0.04:
            return
        level = int(brightness * 4.0 + 0.5)
        if level < 1:
            level = 1
        elif level > 4:
            level = 4
        qx = max(4, int(rx * 0.25 + 0.5) * 4)
        qy = max(4, int(ry * 0.25 + 0.5) * 4)
        thickness = max(1, int(thickness))
        key = (color, qx, qy, level, thickness)
        surf = self._ring_cache.get(key)
        if surf is None:
            surf = pygame.Surface((qx * 2 + 4, qy * 2 + 4))
            surf.fill((0, 0, 0))
            b = level / 4.0
            c = (
                min(255, int(color[0] * b)),
                min(255, int(color[1] * b)),
                min(255, int(color[2] * b)),
            )
            pygame.draw.ellipse(surf, c, pygame.Rect(2, 2, qx * 2, qy * 2), thickness)
            if len(self._ring_cache) > 384:
                self._ring_cache.clear()
            self._ring_cache[key] = surf
        target.blit(
            surf,
            (int(x) - (surf.get_width() >> 1), int(y) - (surf.get_height() >> 1)),
            special_flags=pygame.BLEND_RGB_ADD,
        )
