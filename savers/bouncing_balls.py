#!/usr/bin/env python3
"""Bouncing Balls screensaver.

Inspired by the Waveshare bouncing_balls.py example, rebuilt with pygame
primitives and resolution-independent sizes for the HDMI desktop.
"""

from __future__ import annotations

import math
import random

import pygame

BALL_COLORS = [
    (255, 0, 255),    # Magenta
    (0, 255, 255),    # Cyan
    (255, 255, 0),    # Yellow
    (0, 255, 0),      # Green
    (255, 128, 0),    # Orange
    (128, 0, 255),    # Purple
    (255, 0, 128),    # Hot pink
    (0, 128, 255),    # Blue
    (128, 255, 0),    # Lime
    (255, 255, 255),  # White
]


class BouncingBalls:
    """Classic bouncing balls with trails, bounce sparkles, and a soft glow."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)
        self.max_trail_length = 15
        self.balls = [self._create_ball() for _ in range(8)]
        self.sparkles: list[dict] = []

    def _create_ball(self) -> dict:
        radius = random.uniform(10.0, 28.0) * self.scale
        speed = random.uniform(2.5, 7.0) * self.scale
        angle = random.uniform(0.0, math.tau)
        return {
            "x": random.uniform(radius, max(radius, self.width - radius)),
            "y": random.uniform(radius, max(radius, self.height - radius)),
            "vx": math.cos(angle) * speed,
            "vy": math.sin(angle) * speed,
            "radius": radius,
            "color": random.choice(BALL_COLORS),
            "trail": [],
            "bounce_count": 0,
            "glow_phase": random.uniform(0.0, math.tau),
        }

    def _create_bounce_effect(self, ball: dict) -> None:
        for _ in range(3):
            self.sparkles.append(
                {
                    "x": ball["x"] + random.uniform(-5.0, 5.0) * self.scale,
                    "y": ball["y"] + random.uniform(-5.0, 5.0) * self.scale,
                    "life": 10,
                    "color": ball["color"],
                }
            )
        if len(self.sparkles) > 180:
            self.sparkles = self.sparkles[-180:]

    def update(self) -> None:
        for ball in self.balls:
            ball["trail"].append((int(ball["x"]), int(ball["y"])))
            if len(ball["trail"]) > self.max_trail_length:
                ball["trail"].pop(0)

            ball["x"] += ball["vx"]
            ball["y"] += ball["vy"]

            r = ball["radius"]
            if ball["x"] - r <= 0:
                ball["x"] = r
                ball["vx"] = abs(ball["vx"])
                ball["bounce_count"] += 1
                self._create_bounce_effect(ball)
            elif ball["x"] + r >= self.width:
                ball["x"] = self.width - r
                ball["vx"] = -abs(ball["vx"])
                ball["bounce_count"] += 1
                self._create_bounce_effect(ball)

            if ball["y"] - r <= 0:
                ball["y"] = r
                ball["vy"] = abs(ball["vy"])
                ball["bounce_count"] += 1
                self._create_bounce_effect(ball)
            elif ball["y"] + r >= self.height:
                ball["y"] = self.height - r
                ball["vy"] = -abs(ball["vy"])
                ball["bounce_count"] += 1
                self._create_bounce_effect(ball)

            ball["glow_phase"] += 0.1

            if ball["bounce_count"] > 0 and ball["bounce_count"] % 20 == 0:
                ball["color"] = random.choice(BALL_COLORS)
                ball["bounce_count"] = 0

        for sparkle in self.sparkles:
            sparkle["life"] -= 1
        self.sparkles = [sparkle for sparkle in self.sparkles if sparkle["life"] > 0]

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((0, 0, 0))

        # Fading trails behind each ball.
        for ball in self.balls:
            trail = ball["trail"]
            if not trail:
                continue
            r, g, b = ball["color"]
            count = len(trail)
            for i, (tx, ty) in enumerate(trail):
                if i == 0:
                    continue
                fade = (i / count) * 0.5
                trail_color = (int(r * fade), int(g * fade), int(b * fade))
                trail_size = max(1, int(ball["radius"] * fade * 0.7))
                pygame.draw.circle(surface, trail_color, (tx, ty), trail_size)

        # Bounce sparkles.
        for sparkle in self.sparkles:
            fade = sparkle["life"] / 10.0
            r, g, b = sparkle["color"]
            color = (int(r * fade), int(g * fade), int(b * fade))
            sx = int(sparkle["x"])
            sy = int(sparkle["y"])
            size = max(1, int(round(2 * self.scale)))
            pygame.draw.circle(surface, color, (sx, sy), size)

        # Balls with pulsing glow and highlight.
        ring_step = max(1, int(round(self.scale)))
        for ball in self.balls:
            x = int(ball["x"])
            y = int(ball["y"])
            radius = max(1, int(ball["radius"]))
            glow_intensity = 0.5 + 0.5 * math.sin(ball["glow_phase"])
            r, g, b = ball["color"]

            for offset in (3, 2, 1):
                glow_r = radius + offset * ring_step
                glow_fade = (4 - offset) / 3.0 * glow_intensity
                glow_color = (
                    int(r * glow_fade * 0.3),
                    int(g * glow_fade * 0.3),
                    int(b * glow_fade * 0.3),
                )
                if glow_color != (0, 0, 0):
                    pygame.draw.circle(surface, glow_color, (x, y), glow_r, ring_step)

            pygame.draw.circle(surface, ball["color"], (x, y), radius)
            pygame.draw.circle(surface, (255, 255, 255), (x, y), radius, max(1, ring_step))

            highlight_size = max(1, radius // 3)
            highlight_x = x - radius // 3
            highlight_y = y - radius // 3
            highlight_color = (
                min(255, r + 100),
                min(255, g + 100),
                min(255, b + 100),
            )
            pygame.draw.circle(
                surface, highlight_color, (highlight_x, highlight_y), highlight_size
            )
