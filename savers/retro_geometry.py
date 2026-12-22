#!/usr/bin/env python3
"""Retro Geometry screensaver for the HDMI desktop.

Inspired by the Waveshare 1.44" retro_geometry.py example, rebuilt with
pygame primitives and resolution-independent sizes for the 800x480 desktop.
"""

from __future__ import annotations

import math
import random

import pygame

RETRO_COLORS = [
    (255, 0, 255),    # Magenta
    (0, 255, 255),    # Cyan
    (255, 255, 0),    # Yellow
    (0, 255, 0),      # Green
    (255, 128, 0),    # Orange
    (128, 0, 255),    # Purple
    (255, 0, 128),    # Hot pink
    (0, 128, 255),    # Blue
    (128, 255, 0),    # Lime
    (255, 128, 128),  # Light red
    (128, 255, 255),  # Light cyan
    (255, 255, 128),  # Light yellow
]

SHAPE_TYPES = ("circle", "rectangle", "triangle", "line", "polygon")


class RetroGeometry:
    """Classic 1990s geometric shapes bouncing, pulsing, and fading."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.line_width = max(2, round(self.unit / 160))
        self.grid_spacing = max(20, self.unit // 20)
        self.max_shapes = 26
        self.time = 0
        self.shapes: list[dict] = []

        # Seed a handful so the first frame is already interesting.
        for _ in range(10):
            shape = self.create_shape()
            shape["life"] = random.randint(80, shape["max_life"])
            self.shapes.append(shape)

    def create_shape(self) -> dict:
        shape_type = random.choice(SHAPE_TYPES)
        size = random.uniform(self.unit * 0.03, self.unit * 0.11)
        max_life = random.randint(180, 520)
        return {
            "type": shape_type,
            "x": random.uniform(0, self.width),
            "y": random.uniform(0, self.height),
            "size": size,
            "color": random.choice(RETRO_COLORS),
            "angle": random.uniform(0, math.tau),
            "speed": random.uniform(0.6, 2.6) * (self.unit / 480.0),
            "rotation_speed": random.uniform(-0.035, 0.035),
            "direction": random.uniform(0, math.tau),
            "life": max_life,
            "max_life": max_life,
            "pulse_speed": random.uniform(0.04, 0.12),
            "pulse_phase": random.uniform(0, math.tau),
            "width": random.uniform(self.unit * 0.02, self.unit * 0.10),
            "height": random.uniform(self.unit * 0.02, self.unit * 0.10),
            "sides": random.choice((5, 6)),
        }

    def update(self) -> None:
        self.time += 1

        self.shapes = [shape for shape in self.shapes if shape["life"] > 0]

        if len(self.shapes) < self.max_shapes and random.random() < 0.14:
            self.shapes.append(self.create_shape())

        margin = self.unit * 0.06
        for shape in self.shapes:
            dx = math.cos(shape["direction"]) * shape["speed"]
            dy = math.sin(shape["direction"]) * shape["speed"]
            shape["x"] += dx
            shape["y"] += dy

            if shape["x"] < margin and dx < 0:
                shape["direction"] = math.pi - shape["direction"]
            elif shape["x"] > self.width - margin and dx > 0:
                shape["direction"] = math.pi - shape["direction"]
            if shape["y"] < margin and dy < 0:
                shape["direction"] = -shape["direction"]
            elif shape["y"] > self.height - margin and dy > 0:
                shape["direction"] = -shape["direction"]
            shape["x"] = max(margin, min(self.width - margin, shape["x"]))
            shape["y"] = max(margin, min(self.height - margin, shape["y"]))

            shape["angle"] += shape["rotation_speed"]
            shape["life"] -= 1

    def _current_size(self, shape: dict) -> float:
        pulse = 1.0 + 0.28 * math.sin(
            self.time * shape["pulse_speed"] + shape["pulse_phase"]
        )
        return max(2.0, shape["size"] * pulse)

    @staticmethod
    def _current_color(shape: dict) -> tuple[int, int, int]:
        # Quick fade in/out at the beginning/end of life, full brightness between.
        life = shape["life"]
        max_life = shape["max_life"]
        fade_frames = max(1, min(40, max_life // 5))
        if life < fade_frames:
            factor = life / fade_frames
        elif max_life - life < fade_frames:
            factor = (max_life - life) / fade_frames
        else:
            factor = 1.0
        r, g, b = shape["color"]
        return int(r * factor), int(g * factor), int(b * factor)

    def _draw_shape(self, surface: pygame.Surface, shape: dict) -> None:
        x = int(shape["x"])
        y = int(shape["y"])
        size = int(self._current_size(shape))
        color = self._current_color(shape)
        angle = shape["angle"]
        lw = self.line_width
        shape_type = shape["type"]

        if shape_type == "circle":
            rect = pygame.Rect(x - size, y - size, size * 2, size * 2)
            pygame.draw.ellipse(surface, color, rect, lw)
        elif shape_type == "rectangle":
            w = int(shape["width"])
            h = int(shape["height"])
            rect = pygame.Rect(x - w // 2, y - h // 2, w, h)
            pygame.draw.rect(surface, color, rect, lw)
        elif shape_type == "triangle":
            points = [
                (
                    int(x + size * math.cos(angle + i * math.tau / 3)),
                    int(y + size * math.sin(angle + i * math.tau / 3)),
                )
                for i in range(3)
            ]
            pygame.draw.polygon(surface, color, points, lw)
        elif shape_type == "line":
            dx = size * math.cos(angle)
            dy = size * math.sin(angle)
            pygame.draw.line(
                surface,
                color,
                (int(x - dx), int(y - dy)),
                (int(x + dx), int(y + dy)),
                max(2, lw + 1),
            )
        else:  # polygon
            sides = shape["sides"]
            points = [
                (
                    int(x + size * math.cos(angle + i * math.tau / sides)),
                    int(y + size * math.sin(angle + i * math.tau / sides)),
                )
                for i in range(sides)
            ]
            pygame.draw.polygon(surface, color, points, lw)

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((0, 0, 0))

        # A retro grid appears periodically.
        if self.time % 480 < 120:
            grid_color = (28, 28, 36)
            spacing = self.grid_spacing
            for gx in range(0, self.width, spacing):
                pygame.draw.line(surface, grid_color, (gx, 0), (gx, self.height), 1)
            for gy in range(0, self.height, spacing):
                pygame.draw.line(surface, grid_color, (0, gy), (self.width, gy), 1)

        for shape in self.shapes:
            self._draw_shape(surface, shape)

        # Subtle scanline shimmer.
        if random.random() < 0.12:
            scan_color = (18, 18, 22)
            for gy in range(0, self.height, 4):
                if random.random() < 0.35:
                    pygame.draw.line(surface, scan_color, (0, gy), (self.width, gy), 1)
