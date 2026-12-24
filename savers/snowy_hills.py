#!/usr/bin/env python3
"""Snowy Hills screensaver.

A quiet winter night: twinkling stars, layered snowy hills, drifting
snowflakes, and snow that gradually piles up on the foreground hills.
"""

from __future__ import annotations

import math
import random

import pygame

SKY_TOP = (5, 10, 28)
SKY_BOTTOM = (24, 40, 72)
SNOW_COLORS = [
    (255, 255, 255),
    (235, 245, 255),
    (215, 232, 255),
    (200, 225, 255),
]


class SnowyHills:
    """Falling snow that accumulates on rolling hills under a starry sky."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        self.stars = [
            {
                "x": random.uniform(0, width),
                "y": random.uniform(0, height * 0.62),
                "size": random.choice((1, 1, 1, 2)),
                "phase": random.uniform(0, math.tau),
                "speed": random.uniform(0.02, 0.08),
                "brightness": random.uniform(0.5, 1.0),
            }
            for _ in range(max(40, int(width * height / 9000)))
        ]

        self._background = self._build_background()

        # Foreground hill profile (left to right), used for snow settling.
        self.col_step = max(2, int(round(3 * self.scale)))
        self.columns = self.width // self.col_step + 2
        self.foreground_y = [self._foreground_height(i * self.col_step) for i in range(self.columns)]
        self.snow_depth = [0.0] * self.columns
        self.max_snow = max(6.0, self.unit * 0.085)

        self.moon = {
            "x": width * 0.82,
            "y": height * 0.18,
            "radius": max(14.0, self.unit * 0.065),
        }

        self.max_flakes = max(120, int(width * height / 3200))
        self.flakes: list[dict] = []
        for _ in range(self.max_flakes // 3):
            self.flakes.append(self._create_flake(initial=True))

    def _build_background(self) -> pygame.Surface:
        bg = pygame.Surface((self.width, self.height))
        bands = 32
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(int(SKY_TOP[i] + (SKY_BOTTOM[i] - SKY_TOP[i]) * t) for i in range(3))
            y0 = band * self.height // bands
            y1 = (band + 1) * self.height // bands
            pygame.draw.rect(bg, color, pygame.Rect(0, y0, self.width, y1 - y0))

        # Distant hill layer.
        self._draw_hill_layer(
            bg,
            base=self.height * 0.74,
            amp=self.height * 0.09,
            freq=1.4,
            phase=0.8,
            color=(36, 54, 88),
        )
        # Mid hill layer.
        self._draw_hill_layer(
            bg,
            base=self.height * 0.82,
            amp=self.height * 0.07,
            freq=2.1,
            phase=2.4,
            color=(48, 70, 108),
        )
        return bg

    def _draw_hill_layer(
        self, surface: pygame.Surface, base: float, amp: float, freq: float, phase: float, color
    ) -> None:
        points = [(0, self.height)]
        steps = 80
        for i in range(steps + 1):
            x = self.width * i / steps
            t = x / max(1, self.width)
            y = base - amp * math.sin(t * math.pi * freq + phase) - amp * 0.3 * math.sin(t * math.pi * freq * 2.3 + phase)
            points.append((x, y))
        points.append((self.width, self.height))
        pygame.draw.polygon(surface, color, points)

    def _foreground_height(self, x: float) -> float:
        t = x / max(1, self.width)
        base = self.height * 0.88
        amp = self.height * 0.055
        return base - amp * math.sin(t * math.pi * 1.7 + 0.4) - amp * 0.35 * math.sin(t * math.pi * 3.1)

    def _create_flake(self, initial: bool = False) -> dict:
        depth = random.uniform(0.35, 1.0)
        return {
            "x": random.uniform(0, self.width),
            "y": random.uniform(-self.height, self.height) if initial else random.uniform(-self.unit * 0.08, -2),
            "vy": random.uniform(0.5, 1.6) * depth * self.scale,
            "vx": random.uniform(-0.35, 0.35) * self.scale,
            "sway": random.uniform(0, math.tau),
            "sway_speed": random.uniform(0.015, 0.045),
            "sway_amp": random.uniform(0.2, 0.7) * self.scale,
            "radius": max(1, int(round(random.choice((1, 1, 2, 2, 3)) * depth * self.scale))),
            "color": random.choice(SNOW_COLORS),
            "depth": depth,
        }

    def update(self) -> None:
        for star in self.stars:
            star["phase"] += star["speed"]

        while len(self.flakes) < self.max_flakes:
            if random.random() < 0.35:
                self.flakes.append(self._create_flake())
            else:
                break

        for flake in self.flakes[:]:
            flake["sway"] += flake["sway_speed"]
            flake["x"] += flake["vx"] + math.sin(flake["sway"]) * flake["sway_amp"] * 0.25
            flake["y"] += flake["vy"]

            col = max(0, min(self.columns - 1, int(flake["x"] / self.col_step)))
            ground = self.foreground_y[col] - self.snow_depth[col]
            if flake["y"] >= ground:
                # Settle: add a little snow, capped so it only fills up "a bit".
                if self.snow_depth[col] < self.max_snow:
                    self.snow_depth[col] = min(
                        self.max_snow, self.snow_depth[col] + random.uniform(0.25, 0.7) * self.scale
                    )
                self.flakes.remove(flake)
                if random.random() < 0.55:
                    self.flakes.append(self._create_flake())
            elif flake["x"] < -20 or flake["x"] > self.width + 20:
                self.flakes.remove(flake)

        # Gentle drift: snow levels slightly on its own over time.
        for i in range(1, self.columns - 1):
            avg = (self.snow_depth[i - 1] + self.snow_depth[i + 1]) * 0.5
            if avg > self.snow_depth[i]:
                self.snow_depth[i] = min(self.max_snow, self.snow_depth[i] + (avg - self.snow_depth[i]) * 0.08)

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self._background, (0, 0))

        # Moon with a soft halo.
        mx, my, mr = int(self.moon["x"]), int(self.moon["y"]), int(self.moon["radius"])
        for i in range(4, 0, -1):
            halo_r = mr + i * max(2, int(4 * self.scale))
            shade = 26 - i * 4
            pygame.draw.circle(surface, (shade, shade + 6, shade + 18), (mx, my), halo_r)
        pygame.draw.circle(surface, (235, 238, 220), (mx, my), mr)
        pygame.draw.circle(surface, (210, 215, 200), (mx - mr // 4, my - mr // 5), max(1, mr // 6))

        # Stars.
        for star in self.stars:
            twinkle = 0.55 + 0.45 * math.sin(star["phase"])
            b = int(255 * twinkle * star["brightness"])
            color = (b, b, min(255, b + 20))
            pygame.draw.circle(surface, color, (int(star["x"]), int(star["y"])), star["size"])

        # Foreground hill with accumulated snow cap.
        base_points = [(0, self.height)]
        snow_points = []
        for i in range(self.columns):
            x = min(self.width, i * self.col_step)
            y = self.foreground_y[i]
            base_points.append((x, y))
            snow_points.append((x, y - self.snow_depth[i]))
        base_points.append((self.width, self.height))
        pygame.draw.polygon(surface, (18, 28, 48), base_points)

        if len(snow_points) >= 2:
            cap = [(0, self.height)]
            cap.extend(snow_points)
            cap.append((self.width, self.height))
            pygame.draw.polygon(surface, (226, 238, 252), cap)
            # Subtle blue shadow line along the snow top edge.
            pygame.draw.lines(surface, (180, 205, 238), False, [(int(x), int(y)) for x, y in snow_points], max(1, int(self.scale)))

        # Snowflakes.
        for flake in self.flakes:
            x, y = int(flake["x"]), int(flake["y"])
            if y < -flake["radius"] or y > self.height + flake["radius"]:
                continue
            r, g, b = flake["color"]
            alpha = 0.55 + 0.45 * flake["depth"]
            color = (int(r * alpha), int(g * alpha), int(b * alpha))
            pygame.draw.circle(surface, color, (x, y), flake["radius"])
