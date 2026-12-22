#!/usr/bin/env python3
"""Campfire screensaver.

Full-width fire effect inspired by the Waveshare campfire.py example,
rebuilt with pygame primitives and resolution-independent sizing.
"""

from __future__ import annotations

import math
import random

import pygame

CAMPFIRE_COLORS = [
    (60, 0, 0),       # Dark ember
    (120, 0, 0),      # Deep red
    (180, 0, 0),      # Red
    (255, 50, 0),     # Red-orange
    (255, 100, 0),    # Orange
    (255, 150, 0),    # Light orange
    (255, 200, 50),   # Yellow-orange
    (255, 255, 100),  # Yellow
]

SPARK_COLORS = [
    (255, 100, 0),
    (255, 150, 50),
    (255, 200, 100),
]


class Campfire:
    """Flickering fire spanning the screen with a warm glow and rising sparks."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        self.center_x = width / 2.0
        self.fire_base_y = height - max(12, self.unit * 0.04)
        self.time = 0
        self.sparks: list[dict] = []

        self.flame_tongues: list[dict] = []
        tongue_count = max(10, int(round(width / max(20.0, self.unit * 0.075))))
        margin = width * 0.03
        usable_width = max(1.0, width - 2 * margin)
        for i in range(tongue_count):
            position = i / max(1, tongue_count - 1)
            x = margin + position * usable_width
            x += random.uniform(-1.0, 1.0) * (usable_width / tongue_count) * 0.35
            # Taller in the middle, shorter at the edges.
            envelope = 0.72 + 0.55 * math.sin(math.pi * position)
            base_height = (
                random.uniform(self.unit * 0.20, self.unit * 0.36) * envelope
            )
            base_height = min(base_height, self.height * 0.62)
            self.flame_tongues.append(
                {
                    "x": x,
                    "base_height": base_height,
                    "current_height": 0,
                    "flicker_phase": random.uniform(0.0, math.tau),
                    "flicker_speed": random.uniform(0.07, 0.17),
                    "sway_phase": random.uniform(0.0, math.tau),
                    "sway_speed": random.uniform(0.05, 0.13),
                    "sway_amount": random.uniform(0.4, 1.2) * self.unit * 0.035,
                    "width": random.uniform(self.unit * 0.08, self.unit * 0.15),
                }
            )

    def update(self) -> None:
        self.time += 1

        for tongue in self.flame_tongues:
            tongue["flicker_phase"] += tongue["flicker_speed"]
            tongue["sway_phase"] += tongue["sway_speed"]
            phase = tongue["flicker_phase"]
            flicker = 0.68 + 0.22 * math.sin(phase) + 0.10 * math.sin(phase * 2.3 + 1.7)
            tongue["current_height"] = max(
                2, int(tongue["base_height"] * max(0.25, flicker))
            )

        if random.random() < 0.55:
            margin = self.width * 0.04
            for _ in range(random.randint(1, 3)):
                life = random.randint(20, 50)
                self.sparks.append(
                    {
                        "x": random.uniform(margin, self.width - margin),
                        "y": self.fire_base_y
                        - random.uniform(0.05, 0.42) * self.unit,
                        "vx": random.uniform(-0.4, 0.4) * self.scale,
                        "vy": random.uniform(-1.5, -0.5) * self.scale,
                        "life": life,
                        "max_life": life,
                        "color": random.choice(SPARK_COLORS),
                    }
                )
        if len(self.sparks) > 160:
            self.sparks = self.sparks[-160:]

        for spark in self.sparks:
            spark["x"] += spark["vx"]
            spark["y"] += spark["vy"]
            spark["life"] -= 1
        self.sparks = [spark for spark in self.sparks if spark["life"] > 0]

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((5, 5, 15))

        # Ember bed along the bottom.
        base_rect = pygame.Rect(
            0, int(self.fire_base_y), self.width, self.height - int(self.fire_base_y)
        )
        pygame.draw.rect(surface, (22, 7, 2), base_rect)

        # Wide warm glow across the base.
        glow_w = self.width * 1.15
        glow_h = self.unit * 0.30
        for factor, color in (
            (1.0, (12, 4, 2)),
            (0.75, (20, 7, 3)),
            (0.50, (30, 10, 4)),
            (0.30, (44, 15, 5)),
        ):
            rect = pygame.Rect(
                int(self.center_x - glow_w * factor / 2),
                int(self.fire_base_y - glow_h * factor * 0.45),
                int(glow_w * factor),
                int(glow_h * factor),
            )
            pygame.draw.ellipse(surface, color, rect)

        step_y = max(4, int(round(7 * self.scale)))
        segment_height = max(7, int(round(15 * self.scale)))

        for tongue in self.flame_tongues:
            x_base = tongue["x"]
            height = tongue["current_height"]
            width = tongue["width"]
            segments = max(1, int(height / step_y))
            sway_phase = tongue["sway_phase"]

            for i in range(segments):
                y = int(self.fire_base_y - i * step_y)
                if y < 0:
                    break
                progress = i / segments
                segment_width = max(2.0, width * (1.0 - progress * 0.74))
                color_index = min(
                    len(CAMPFIRE_COLORS) - 1,
                    int(progress * len(CAMPFIRE_COLORS)),
                )
                r, g, b = CAMPFIRE_COLORS[color_index]
                flicker = 0.82 + 0.18 * random.random()
                color = (int(r * flicker), int(g * flicker), int(b * flicker))
                sway = math.sin(sway_phase + progress * 4.0) * tongue["sway_amount"] * progress
                rect = pygame.Rect(
                    int(x_base + sway - segment_width / 2),
                    int(y - segment_height / 2),
                    max(2, int(segment_width)),
                    segment_height,
                )
                pygame.draw.ellipse(surface, color, rect)

        spark_radius = max(1, int(round(2.0 * self.scale)))
        for spark in self.sparks:
            fade = max(0.0, spark["life"] / spark["max_life"])
            r, g, b = spark["color"]
            color = (int(r * fade), int(g * fade), int(b * fade))
            pygame.draw.circle(
                surface,
                color,
                (int(spark["x"]), int(spark["y"])),
                spark_radius,
            )
