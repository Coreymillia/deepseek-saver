#!/usr/bin/env python3
"""Kaleidoscope screensaver.

Inspired by the Waveshare kaleidoscope.py example, rebuilt with pygame
primitives and resolution-independent sizes for the HDMI desktop.
"""

from __future__ import annotations

import math
import random

import pygame

KALEIDO_COLORS = [
    (255, 0, 128),    # Hot pink
    (128, 0, 255),    # Purple
    (0, 128, 255),    # Blue
    (0, 255, 255),    # Cyan
    (0, 255, 128),    # Green-cyan
    (128, 255, 0),    # Lime
    (255, 255, 0),    # Yellow
    (255, 128, 0),    # Orange
    (255, 0, 0),      # Red
    (255, 0, 255),    # Magenta
    (128, 128, 255),  # Light purple
    (255, 128, 128),  # Light pink
]

SHAPES = ("circle", "square", "diamond", "star")


class Kaleidoscope:
    """Symmetrical rotating patterns mirrored around a circular field."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        self.center_x = width // 2
        self.center_y = height // 2
        self.radius = max(16, self.unit // 2 - int(round(14 * self.scale)))

        self.segments = 6
        self.rotation_angle = 0.0
        self.rotation_speed = 0.015
        self.max_elements = 12
        self.pattern_elements = [
            self._create_pattern_element() for _ in range(self.max_elements)
        ]

    def _create_pattern_element(self) -> dict:
        segment_angle = math.tau / self.segments
        size_low = max(3, int(round(7 * self.scale)))
        size_high = max(size_low + 1, int(round(23 * self.scale)))
        return {
            "angle": random.uniform(0.0, segment_angle),
            "distance": random.uniform(self.radius * 0.06, self.radius * 0.82),
            "color": random.choice(KALEIDO_COLORS),
            "size": random.randint(size_low, size_high),
            "shape": random.choice(SHAPES),
            "rotation": random.uniform(0.0, math.tau),
            "rotation_speed": random.uniform(-0.1, 0.1),
            "pulse_phase": random.uniform(0.0, math.tau),
            "pulse_speed": random.uniform(0.05, 0.15),
            "life": random.randint(240, 720),
        }

    def update(self) -> None:
        self.rotation_angle += self.rotation_speed

        for element in self.pattern_elements[:]:
            element["rotation"] += element["rotation_speed"]
            element["pulse_phase"] += element["pulse_speed"]
            element["life"] -= 1

            element["angle"] += random.uniform(-0.005, 0.005)
            element["distance"] += random.uniform(-0.6, 0.6) * self.scale
            element["distance"] = max(
                self.radius * 0.05,
                min(self.radius * 0.85, element["distance"]),
            )

            if element["life"] <= 0:
                self.pattern_elements.remove(element)

        while len(self.pattern_elements) < self.max_elements:
            self.pattern_elements.append(self._create_pattern_element())

    def _mirrored_positions(self, angle: float, distance: float) -> list[tuple[int, int]]:
        positions: list[tuple[int, int]] = []
        segment_angle = math.tau / self.segments
        for i in range(self.segments):
            base = self.rotation_angle + i * segment_angle
            for mirrored_angle in (base + angle, base - angle):
                x = self.center_x + distance * math.cos(mirrored_angle)
                y = self.center_y + distance * math.sin(mirrored_angle)
                positions.append((int(round(x)), int(round(y))))
        return positions

    @staticmethod
    def _draw_shape(surface: pygame.Surface, x: int, y: int, element: dict) -> None:
        pulse = 1.0 + 0.3 * math.sin(element["pulse_phase"])
        actual_size = max(1, int(element["size"] * pulse))
        color = element["color"]
        shape = element["shape"]

        if shape == "circle":
            pygame.draw.circle(surface, color, (x, y), actual_size)
        elif shape == "square":
            pygame.draw.rect(
                surface,
                color,
                pygame.Rect(
                    x - actual_size, y - actual_size,
                    actual_size * 2, actual_size * 2,
                ),
            )
        elif shape == "diamond":
            points = [
                (x, y - actual_size),
                (x + actual_size, y),
                (x, y + actual_size),
                (x - actual_size, y),
            ]
            pygame.draw.polygon(surface, color, points)
        else:  # star
            rotation = element["rotation"]
            points = []
            for i in range(8):
                angle = rotation + i * math.pi / 4
                r = actual_size if i % 2 == 0 else actual_size * 0.5
                points.append(
                    (
                        int(round(x + r * math.cos(angle))),
                        int(round(y + r * math.sin(angle))),
                    )
                )
            pygame.draw.polygon(surface, color, points)

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((10, 10, 20))

        if random.random() < 0.1:
            pygame.draw.circle(
                surface,
                (50, 50, 50),
                (self.center_x, self.center_y),
                self.radius,
                1,
            )

        radius_sq = self.radius * self.radius
        for element in self.pattern_elements:
            for x, y in self._mirrored_positions(element["angle"], element["distance"]):
                dx = x - self.center_x
                dy = y - self.center_y
                if dx * dx + dy * dy <= radius_sq:
                    self._draw_shape(surface, x, y, element)
