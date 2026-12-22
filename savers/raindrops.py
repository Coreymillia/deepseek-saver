#!/usr/bin/env python3
"""Raindrops screensaver.

Inspired by the Waveshare raindrops.py example, rebuilt with pygame for
the desktop: falling streaks, splashes, and accumulating puddles.
"""

from __future__ import annotations

import random

import pygame

WATER_COLORS = [
    (173, 216, 230),  # Light blue
    (135, 206, 235),  # Sky blue
    (176, 224, 230),  # Powder blue
    (240, 248, 255),  # Alice blue
    (230, 230, 250),  # Lavender
    (200, 200, 255),  # Light periwinkle
]


class Raindrops:
    """Realistic falling rain with wind drift, splashes, and puddles."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        self.max_puddle_height = max(4.0, self.unit * 0.022)
        self.max_splashes = 80

        self.stream_spacing = max(8, int(round(14 * self.scale)))
        self.raindrop_streams: list[dict] = []
        for x in range(self.stream_spacing // 2, self.width, self.stream_spacing):
            self.raindrop_streams.append(
                {
                    "x": x,
                    "drops": [],
                    "spawn_timer": random.randint(0, 50),
                    "wind_offset": random.uniform(-0.8, 0.8) * self.scale,
                }
            )

        self.puddles: dict[int, float] = {}
        self.splashes: list[dict] = []
        self._background = self._build_background()

    def _build_background(self) -> pygame.Surface:
        background = pygame.Surface((self.width, self.height))
        top = (10, 12, 28)
        bottom = (24, 28, 52)
        bands = 24
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(
                int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)
            )
            y0 = band * self.height // bands
            y1 = (band + 1) * self.height // bands
            pygame.draw.rect(
                background, color, pygame.Rect(0, y0, self.width, y1 - y0)
            )
        return background

    def _create_raindrop(self, stream: dict) -> dict:
        size = random.choice(("small", "medium", "large"))
        if size == "small":
            length = self.unit * 0.012
            width = 1
            speed_factor = 0.010
        elif size == "medium":
            length = self.unit * 0.025
            width = max(1, int(round(self.scale)))
            speed_factor = 0.014
        else:
            length = self.unit * 0.045
            width = max(1, int(round(1.5 * self.scale)))
            speed_factor = 0.019

        speed = random.uniform(0.75, 1.25) * speed_factor * self.unit
        wind = stream["wind_offset"] * random.uniform(0.6, 1.4)
        return {
            "x": float(stream["x"]),
            "y": random.uniform(-self.unit * 0.05, -self.unit * 0.01),
            "vx": wind + random.uniform(-0.2, 0.2) * self.scale,
            "vy": speed,
            "length": length,
            "width": width,
            "color": random.choice(WATER_COLORS),
            "size": size,
        }

    def _create_splash(self, x: float, y: float, intensity: int) -> None:
        if len(self.splashes) >= self.max_splashes:
            return
        particles = []
        for _ in range(intensity):
            life = random.randint(10, 22)
            particles.append(
                {
                    "x": x,
                    "y": y,
                    "vx": random.uniform(-2.2, 2.2) * self.scale,
                    "vy": -random.uniform(1.0, 3.0) * self.scale,
                    "life": life,
                    "max_life": life,
                    "color": random.choice(WATER_COLORS),
                }
            )
        self.splashes.append({"life": 22, "particles": particles})

    def _add_puddle(self, x: int) -> None:
        bucket = int(round(x / self.stream_spacing)) * self.stream_spacing
        current = self.puddles.get(bucket, 0.0)
        self.puddles[bucket] = min(self.max_puddle_height, current + 0.6 * self.scale)

    def update(self) -> None:
        for stream in self.raindrop_streams:
            if stream["spawn_timer"] <= 0:
                if random.random() < 0.60:
                    stream["drops"].append(self._create_raindrop(stream))
                stream["spawn_timer"] = random.randint(10, 42)
            else:
                stream["spawn_timer"] -= 1

            for drop in stream["drops"][:]:
                drop["x"] += drop["vx"]
                drop["y"] += drop["vy"]

                puddle_height = self.puddles.get(
                    int(round(stream["x"] / self.stream_spacing))
                    * self.stream_spacing,
                    0.0,
                )
                hit_surface = drop["y"] >= self.height - 1 - puddle_height
                if hit_surface:
                    intensity = {"small": 2, "medium": 3, "large": 5}[drop["size"]]
                    self._create_splash(drop["x"], self.height - 2, intensity)
                    self._add_puddle(drop["x"])
                    stream["drops"].remove(drop)
                elif drop["y"] > self.height + self.unit * 0.05:
                    stream["drops"].remove(drop)

        for bucket in list(self.puddles):
            self.puddles[bucket] = max(
                0.0, self.puddles[bucket] - 0.015 * self.scale
            )
            if self.puddles[bucket] <= 0.0:
                del self.puddles[bucket]

        for splash in self.splashes[:]:
            splash["life"] -= 1
            for particle in splash["particles"][:]:
                particle["life"] -= 1
                particle["x"] += particle["vx"]
                particle["y"] += particle["vy"]
                particle["vy"] += 0.20 * self.scale
                if particle["life"] <= 0:
                    splash["particles"].remove(particle)
            if splash["life"] <= 0 or not splash["particles"]:
                self.splashes.remove(splash)

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self._background, (0, 0))

        puddle_width = max(4, int(round(self.stream_spacing * 0.75)))
        puddle_color = (72, 118, 168)
        puddle_highlight = (110, 155, 200)
        for x, height in self.puddles.items():
            h = max(1, int(round(height)))
            rect = pygame.Rect(
                x - puddle_width // 2,
                self.height - h,
                puddle_width,
                h,
            )
            pygame.draw.rect(surface, puddle_color, rect)
            pygame.draw.line(
                surface,
                puddle_highlight,
                (rect.left, rect.top),
                (rect.right - 1, rect.top),
                1,
            )

        for stream in self.raindrop_streams:
            for drop in stream["drops"]:
                x = int(drop["x"])
                y = int(drop["y"])
                length = int(drop["length"])
                if y < 0 or y > self.height:
                    continue
                trail_scale = length / max(1.0, drop["vy"])
                top_x = int(x - drop["vx"] * trail_scale)
                top_y = int(y - length)
                pygame.draw.line(
                    surface,
                    drop["color"],
                    (top_x, max(0, top_y)),
                    (x, y),
                    drop["width"],
                )
                pygame.draw.circle(
                    surface,
                    drop["color"],
                    (x, y),
                    max(1, drop["width"]),
                )

        splash_radius = max(1, int(round(1.5 * self.scale)))
        for splash in self.splashes:
            for particle in splash["particles"]:
                fade = particle["life"] / particle["max_life"]
                r, g, b = particle["color"]
                color = (int(r * fade), int(g * fade), int(b * fade))
                pygame.draw.circle(
                    surface,
                    color,
                    (int(particle["x"]), int(particle["y"])),
                    splash_radius,
                )
