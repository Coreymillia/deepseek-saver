#!/usr/bin/env python3
"""Sierpinski Triangle screensaver.

Inspired by the Waveshare sierpinski.py chaos-game example, rebuilt with
pygame and a persistent fading canvas so it stays inexpensive at desktop
resolution.
"""

from __future__ import annotations

import math
import random

import pygame

SIERPINSKI_COLORS = [
    (255, 0, 255),    # Magenta
    (0, 255, 255),    # Cyan
    (255, 255, 0),    # Yellow
    (255, 100, 100),  # Light red
    (100, 255, 100),  # Light green
    (100, 100, 255),  # Light blue
]


class SierpinskiTriangle:
    """Chaos-game Sierpinski triangle with slowly rotating vertices."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)
        self.center = (width / 2.0, height / 2.0)

        margin = self.unit * 0.08
        self.original_vertices = [
            (width / 2.0, margin),
            (margin, height - margin),
            (width - margin, height - margin),
        ]
        self.vertices = list(self.original_vertices)
        self.current_point = (width / 2.0, height / 2.0)

        self.rotation_angle = 0.0
        self.rotation_speed = 0.008
        self.color_time = 0.0
        self.point_radius = max(1, int(round(1.5 * self.scale)))
        self.vertex_radius = max(3, int(round(4.0 * self.scale)))

        self.canvas = pygame.Surface((width, height))
        self.canvas.fill((0, 0, 20))

    def _rotate_point(
        self, point: tuple[float, float], angle: float
    ) -> tuple[float, float]:
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)
        x = point[0] - self.center[0]
        y = point[1] - self.center[1]
        return (
            x * cos_a - y * sin_a + self.center[0],
            x * sin_a + y * cos_a + self.center[1],
        )

    def _frame_colors(self) -> list[tuple[int, int, int]]:
        colors = []
        for i in range(len(self.vertices)):
            base = SIERPINSKI_COLORS[i % len(SIERPINSKI_COLORS)]
            shift = 1.0 + 0.3 * math.sin(self.color_time + i)
            colors.append(
                tuple(max(0, min(255, int(channel * shift))) for channel in base)
            )
        return colors

    def update(self) -> None:
        # Fade old points slightly, then add new ones for a glowing trail.
        self.canvas.fill((252, 252, 252), special_flags=pygame.BLEND_RGB_MULT)

        self.rotation_angle += self.rotation_speed
        self.color_time += 0.02
        self.vertices = [
            self._rotate_point(vertex, self.rotation_angle)
            for vertex in self.original_vertices
        ]

        colors = self._frame_colors()
        for _ in range(50):
            index = random.randrange(3)
            vx, vy = self.vertices[index]
            cx, cy = self.current_point
            cx = (cx + vx) / 2.0
            cy = (cy + vy) / 2.0
            self.current_point = (cx, cy)
            pygame.draw.circle(
                self.canvas,
                colors[index],
                (int(cx), int(cy)),
                self.point_radius,
            )

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.canvas, (0, 0))

        colors = self._frame_colors()
        for i, (vx, vy) in enumerate(self.vertices):
            pygame.draw.circle(
                surface,
                colors[i],
                (int(round(vx)), int(round(vy))),
                self.vertex_radius,
            )
