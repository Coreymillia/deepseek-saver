#!/usr/bin/env python3
"""Dragon Curve screensaver.

Inspired by the Waveshare dragon_curve.py example, rebuilt with a correct
Heighway dragon L-system (F -> F+G, G -> F-G) and resolution-independent
pygame rendering so it cannot grow exponentially out of control.
"""

from __future__ import annotations

import math
import random

import pygame

DRAGON_COLORS = [
    (255, 0, 0),      # Red
    (255, 128, 0),    # Orange
    (255, 255, 0),    # Yellow
    (128, 255, 0),    # Lime
    (0, 255, 0),      # Green
    (0, 255, 128),    # Cyan-green
    (0, 255, 255),    # Cyan
    (0, 128, 255),    # Blue
    (128, 0, 255),    # Purple
    (255, 0, 255),    # Magenta
]


class DragonCurve:
    """Growing neon Heighway dragon curve with slow rotation."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        self.max_iterations = 12
        self.current_iteration = 1
        self.growth_timer = 0
        self.growth_delay = 90  # Frames per growth step (~3s at 30 FPS)
        self.rotation = 0.0
        self.rotation_speed = 0.008
        self.color_time = 0.0
        self.dragon_colors = list(DRAGON_COLORS)
        self.line_width = max(1, int(round(self.unit / 320.0)))
        self.target_radius = self.unit * 0.42
        self.center = (width / 2.0, height / 2.0)

        self._cache: dict[int, list[tuple[float, float]]] = {}
        self.points = self._get_points(self.current_iteration)

    @staticmethod
    def _generate_raw_points(iterations: int) -> list[tuple[float, float]]:
        sequence = "F"
        for _ in range(iterations):
            parts: list[str] = []
            for char in sequence:
                if char == "F":
                    parts.append("F+G")
                elif char == "G":
                    parts.append("F-G")
                else:
                    parts.append(char)
            sequence = "".join(parts)

        directions = ((1, 0), (0, 1), (-1, 0), (0, -1))
        direction = 0
        x = 0.0
        y = 0.0
        points = [(x, y)]
        for char in sequence:
            if char in ("F", "G"):
                dx, dy = directions[direction]
                x += dx
                y += dy
                points.append((x, y))
            elif char == "+":
                direction = (direction + 1) % 4
            elif char == "-":
                direction = (direction - 1) % 4
        return points

    def _get_points(self, iterations: int) -> list[tuple[float, float]]:
        cached = self._cache.get(iterations)
        if cached is not None:
            return cached

        raw = self._generate_raw_points(iterations)
        xs = [p[0] for p in raw]
        ys = [p[1] for p in raw]
        center_x = (min(xs) + max(xs)) / 2.0
        center_y = (min(ys) + max(ys)) / 2.0
        centered = [(x - center_x, y - center_y) for x, y in raw]
        max_radius = max((math.hypot(x, y) for x, y in centered), default=1.0)
        if max_radius <= 0:
            max_radius = 1.0
        scale = self.target_radius / max_radius
        normalized = [(x * scale, y * scale) for x, y in centered]
        self._cache[iterations] = normalized
        return normalized

    def update(self) -> None:
        self.growth_timer += 1
        self.color_time += 0.02
        self.rotation += self.rotation_speed

        if self.growth_timer >= self.growth_delay:
            self.growth_timer = 0
            self.current_iteration += 1
            if self.current_iteration > self.max_iterations:
                self.current_iteration = 1
                random.shuffle(self.dragon_colors)
            self.points = self._get_points(self.current_iteration)

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((0, 0, 10))

        points = self.points
        if len(points) < 2:
            return

        cos_a = math.cos(self.rotation)
        sin_a = math.sin(self.rotation)
        cx, cy = self.center
        rotated = [
            (
                int(round(cx + x * cos_a - y * sin_a)),
                int(round(cy + x * sin_a + y * cos_a)),
            )
            for x, y in points
        ]

        count = len(rotated)
        chunk_size = max(2, ((count - 1) // 20) + 1)
        color_offset = int(self.color_time * 10)
        for start in range(0, count - 1, chunk_size):
            end = min(count, start + chunk_size + 1)
            base = self.dragon_colors[(start + color_offset) % len(self.dragon_colors)]
            variation = 0.8 + 0.4 * math.sin(self.color_time + start * 0.02)
            color = tuple(
                max(0, min(255, int(channel * variation))) for channel in base
            )
            pygame.draw.lines(
                surface,
                color,
                False,
                rotated[start:end],
                self.line_width,
            )
