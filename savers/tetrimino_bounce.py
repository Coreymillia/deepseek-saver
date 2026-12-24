#!/usr/bin/env python3
"""Bouncing Tetriminos screensaver.

Tetris pieces bounce around the screen, spinning slowly with glowing trails
and bursts of sparks whenever they hit a wall.
"""

from __future__ import annotations

import math
import random

import pygame

PIECES = {
    "I": (((0, 0), (1, 0), (2, 0), (3, 0)), (0, 225, 230)),
    "O": (((0, 0), (1, 0), (0, 1), (1, 1)), (245, 220, 60)),
    "T": (((0, 0), (1, 0), (2, 0), (1, 1)), (175, 85, 240)),
    "S": (((1, 0), (2, 0), (0, 1), (1, 1)), (90, 220, 100)),
    "Z": (((0, 0), (1, 0), (1, 1), (2, 1)), (240, 75, 75)),
    "J": (((0, 0), (0, 1), (1, 1), (2, 1)), (70, 125, 250)),
    "L": (((2, 0), (0, 1), (1, 1), (2, 1)), (250, 150, 50)),
}
SPARKLE_COLORS = [(255, 255, 255), (255, 220, 120), (120, 230, 255), (255, 130, 130), (150, 255, 160)]


class TetriminoBounce:
    """Spinning tetrominoes bouncing with trails, glow, and sparkles."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)
        self.max_trail_length = 12
        self.bg = self._build_background()

        self.block = max(7.0, 14.0 * self.scale)
        self.pieces = [self._create_piece() for _ in range(9)]
        self.sparkles: list[dict] = []

    def _build_background(self) -> pygame.Surface:
        bg = pygame.Surface((self.width, self.height))
        top = (8, 10, 22)
        bottom = (20, 10, 30)
        bands = 30
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            y0 = band * self.height // bands
            y1 = (band + 1) * self.height // bands
            pygame.draw.rect(bg, color, pygame.Rect(0, y0, self.width, y1 - y0))
        # Faint backdrop grid.
        grid = (22, 26, 46)
        step = max(24, int(40 * self.scale))
        for x in range(0, self.width, step):
            pygame.draw.line(bg, grid, (x, 0), (x, self.height), 1)
        for y in range(0, self.height, step):
            pygame.draw.line(bg, grid, (0, y), (self.width, y), 1)
        return bg

    def _piece_radius(self, cells, block: float) -> float:
        max_x = max(x for x, _ in cells) + 1
        max_y = max(y for _, y in cells) + 1
        cx, cy = max_x / 2.0, max_y / 2.0
        farthest = 0.0
        for x, y in cells:
            for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
                dist = math.hypot(x + dx - cx, y + dy - cy)
                farthest = max(farthest, dist)
        return farthest * block

    def _create_piece(self) -> dict:
        name = random.choice(list(PIECES.keys()))
        cells, color = PIECES[name]
        block = self.block
        radius = self._piece_radius(cells, block)
        speed = random.uniform(2.0, 5.2) * self.scale
        angle = random.uniform(0, math.tau)
        return {
            "name": name,
            "cells": cells,
            "color": color,
            "block": block,
            "radius": radius,
            "x": random.uniform(radius, max(radius, self.width - radius)),
            "y": random.uniform(radius, max(radius, self.height - radius)),
            "vx": math.cos(angle) * speed,
            "vy": math.sin(angle) * speed,
            "angle": random.uniform(0, math.tau),
            "spin": random.uniform(-0.055, 0.055),
            "trail": [],
            "glow_phase": random.uniform(0, math.tau),
        }

    def _burst(self, piece: dict) -> None:
        for _ in range(6):
            self.sparkles.append(
                {
                    "x": piece["x"] + random.uniform(-6, 6) * self.scale,
                    "y": piece["y"] + random.uniform(-6, 6) * self.scale,
                    "vx": random.uniform(-2.0, 2.0) * self.scale,
                    "vy": random.uniform(-2.0, 2.0) * self.scale,
                    "life": random.randint(12, 26),
                    "max_life": 26,
                    "color": random.choice(SPARKLE_COLORS),
                }
            )
        if len(self.sparkles) > 220:
            self.sparkles = self.sparkles[-220:]

    def update(self) -> None:
        for p in self.pieces:
            p["trail"].append((int(p["x"]), int(p["y"])))
            if len(p["trail"]) > self.max_trail_length:
                p["trail"].pop(0)

            p["x"] += p["vx"]
            p["y"] += p["vy"]
            p["angle"] += p["spin"]
            p["glow_phase"] += 0.09

            r = p["radius"]
            bounced = False
            if p["x"] - r <= 0:
                p["x"] = r
                p["vx"] = abs(p["vx"])
                bounced = True
            elif p["x"] + r >= self.width:
                p["x"] = self.width - r
                p["vx"] = -abs(p["vx"])
                bounced = True
            if p["y"] - r <= 0:
                p["y"] = r
                p["vy"] = abs(p["vy"])
                bounced = True
            elif p["y"] + r >= self.height:
                p["y"] = self.height - r
                p["vy"] = -abs(p["vy"])
                bounced = True
            if bounced:
                self._burst(p)

        for s in self.sparkles[:]:
            s["life"] -= 1
            s["x"] += s["vx"]
            s["y"] += s["vy"]
            s["vx"] *= 0.96
            s["vy"] *= 0.96
            if s["life"] <= 0:
                self.sparkles.remove(s)

    @staticmethod
    def _rot(dx: float, dy: float, angle: float):
        ca, sa = math.cos(angle), math.sin(angle)
        return (dx * ca - dy * sa, dx * sa + dy * ca)

    def _draw_piece(self, surface: pygame.Surface, p: dict, glow_scale: float = 1.0) -> None:
        cells = p["cells"]
        block = p["block"]
        max_x = max(x for x, _ in cells) + 1
        max_y = max(y for _, y in cells) + 1
        ox, oy = max_x / 2.0, max_y / 2.0
        color = p["color"]
        light = tuple(min(255, c + 75) for c in color)
        dark = tuple(max(0, c - 70) for c in color)

        for cx, cy in cells:
            # Block corners in local piece space around the piece center.
            corners = []
            for dx, dy in ((0, 0), (1, 0), (1, 1), (0, 1)):
                lx = (cx + dx - ox) * block
                ly = (cy + dy - oy) * block
                rx, ry = self._rot(lx, ly, p["angle"])
                corners.append((int(p["x"] + rx), int(p["y"] + ry)))
            pygame.draw.polygon(surface, color, corners)
            # Inner highlight: smaller rotated square.
            inner = []
            for dx, dy in ((0.18, 0.18), (0.82, 0.18), (0.82, 0.82), (0.18, 0.82)):
                lx = (cx + dx - ox) * block
                ly = (cy + dy - oy) * block
                rx, ry = self._rot(lx, ly, p["angle"])
                inner.append((int(p["x"] + rx), int(p["y"] + ry)))
            hi_color = tuple(int(c * 0.55 + lc * 0.35) for c, lc in zip(color, light))
            if glow_scale >= 0.99:
                pygame.draw.polygon(surface, hi_color, inner, max(1, int(block * 0.12)))
            # Edge outline.
            pygame.draw.polygon(surface, dark, corners, max(1, int(round(1.2 * self.scale))))

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))

        # Trails behind pieces.
        for p in self.pieces:
            trail = p["trail"]
            if not trail:
                continue
            r, g, b = p["color"]
            count = len(trail)
            for i, (tx, ty) in enumerate(trail[:-1]):
                fade = (i / max(1, count)) * 0.5
                color = (int(r * fade), int(g * fade), int(b * fade))
                size = max(1, int(p["block"] * (0.3 + fade * 0.9)))
                pygame.draw.rect(surface, color, pygame.Rect(tx - size // 2, ty - size // 2, size, size))

        for s in self.sparkles:
            fade = s["life"] / s["max_life"]
            r, g, b = s["color"]
            color = (int(r * fade), int(g * fade), int(b * fade))
            size = max(1, int(round((1.5 + 1.5 * fade) * self.scale)))
            pygame.draw.circle(surface, color, (int(s["x"]), int(s["y"])), size)

        # Soft glow behind pieces.
        for p in self.pieces:
            glow = 0.4 + 0.6 * (0.5 + 0.5 * math.sin(p["glow_phase"]))
            r, g, b = p["color"]
            gcol = (int(r * glow * 0.22), int(g * glow * 0.22), int(b * glow * 0.22))
            if gcol != (0, 0, 0):
                pygame.draw.circle(surface, gcol, (int(p["x"]), int(p["y"])), int(p["radius"] * 1.1))

        for p in self.pieces:
            self._draw_piece(surface, p)
