#!/usr/bin/env python3
"""Neon Rain screensaver.

Inspired by the Waveshare neon_rain.py example, rebuilt with pygame
primitives: dense tiny neon green and blue shapes falling in streams.
"""

from __future__ import annotations

import random

import pygame

NEON_GREENS = [
    (0, 255, 0),      # Pure neon green
    (50, 255, 50),    # Bright green
    (0, 255, 100),    # Green-cyan
    (100, 255, 0),    # Yellow-green
    (0, 200, 0),      # Deep green
]

NEON_BLUES = [
    (0, 100, 255),    # Neon blue
    (0, 150, 255),    # Bright blue
    (50, 200, 255),   # Cyan-blue
    (0, 255, 255),    # Pure cyan
    (100, 150, 255),  # Purple-blue
]

SHAPES = ("dot", "circle", "square", "diamond", "triangle", "plus")


class NeonRain:
    """Dense streams of tiny neon shapes falling and fading."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        self.stream_spacing = max(9, int(round(12 * self.scale)))
        self.streams: list[dict] = []
        for x in range(self.stream_spacing // 2, self.width, self.stream_spacing):
            self.streams.append(
                {
                    "x": x,
                    "particles": [],
                    "spawn_timer": random.randint(0, 10),
                    "color_bias": random.choice(("green", "blue", "mixed")),
                }
            )

    def _color_for_stream(self, bias: str) -> tuple[int, int, int]:
        if bias == "green" or (bias == "mixed" and random.random() < 0.7):
            return random.choice(NEON_GREENS)
        return random.choice(NEON_BLUES)

    def _spawn_particle(self, stream: dict) -> dict:
        return {
            "shape": random.choice(SHAPES),
            "y": random.uniform(-self.unit * 0.04, -1.0),
            "brightness": 255,
            "speed": random.uniform(0.5, 2.5) * self.scale * 3.0,
            "size": max(1, int(round(random.uniform(1.5, 3.5) * self.scale))),
            "color": self._color_for_stream(stream["color_bias"]),
        }

    def update(self) -> None:
        for stream in self.streams:
            if stream["spawn_timer"] <= 0:
                stream["particles"].append(self._spawn_particle(stream))
                stream["spawn_timer"] = random.randint(5, 14)
            else:
                stream["spawn_timer"] -= 1

            for particle in stream["particles"][:]:
                particle["y"] += particle["speed"]
                particle["brightness"] = max(0, particle["brightness"] - 3)
                if (
                    particle["y"] > self.height + self.unit * 0.04
                    or particle["brightness"] <= 0
                ):
                    stream["particles"].remove(particle)

    @staticmethod
    def _faded(color: tuple[int, int, int], brightness: int) -> tuple[int, int, int]:
        fade = brightness / 255.0
        return int(color[0] * fade), int(color[1] * fade), int(color[2] * fade)

    def _draw_shape(
        self,
        surface: pygame.Surface,
        x: int,
        y: int,
        particle: dict,
        color: tuple[int, int, int],
    ) -> None:
        size = particle["size"]
        shape = particle["shape"]

        if shape == "dot":
            surface.set_at((x, y), color)
        elif shape == "circle":
            pygame.draw.circle(surface, color, (x, y), size)
        elif shape == "square":
            pygame.draw.rect(
                surface, color, pygame.Rect(x - size, y - size, size * 2, size * 2)
            )
        elif shape == "diamond":
            points = [
                (x, y - size),
                (x + size, y),
                (x, y + size),
                (x - size, y),
            ]
            pygame.draw.polygon(surface, color, points)
        elif shape == "triangle":
            points = [
                (x, y - size),
                (x + size, y + size),
                (x - size, y + size),
            ]
            pygame.draw.polygon(surface, color, points)
        else:  # plus
            pygame.draw.line(surface, color, (x - size, y), (x + size, y), 1)
            pygame.draw.line(surface, color, (x, y - size), (x, y + size), 1)

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((0, 0, 0))

        for stream in self.streams:
            x = stream["x"]
            for particle in stream["particles"]:
                y = int(particle["y"])
                if 0 <= y <= self.height:
                    color = self._faded(particle["color"], particle["brightness"])
                    if color != (0, 0, 0):
                        self._draw_shape(surface, x, y, particle, color)
