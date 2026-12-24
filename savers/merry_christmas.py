#!/usr/bin/env python3
"""Merry Christmas screensaver.

A festive greeting with glowing lettering, twinkling holiday string lights,
falling snow, and drifting sparkles.
"""

from __future__ import annotations

import math
import random

import pygame

LIGHT_COLORS = [
    (255, 70, 70),
    (90, 230, 110),
    (255, 205, 80),
    (90, 160, 255),
    (255, 120, 200),
]
SNOW_COLORS = [(255, 255, 255), (225, 238, 255), (200, 222, 255)]


class MerryChristmas:
    """Glowing 'Merry Christmas' greeting with lights and snow."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)
        self.time = 0.0

        self.bg = self._build_background()
        self.stars = [
            {
                "x": random.uniform(0, width),
                "y": random.uniform(0, height * 0.7),
                "size": random.choice((1, 1, 2)),
                "phase": random.uniform(0, math.tau),
                "speed": random.uniform(0.02, 0.07),
            }
            for _ in range(max(35, int(width * height / 11000)))
        ]

        self.lights = []
        count = max(10, int(width / max(1.0, 62 * self.scale)))
        for i in range(count):
            t = i / max(1, count - 1)
            x = self.width * (0.04 + 0.92 * t)
            # Catenary-like sag between anchor points.
            sag = math.sin(t * math.pi) * self.height * 0.055
            y = self.height * 0.09 + sag
            self.lights.append(
                {
                    "x": x,
                    "y": y,
                    "color": LIGHT_COLORS[i % len(LIGHT_COLORS)],
                    "phase": random.uniform(0, math.tau),
                    "speed": random.uniform(0.06, 0.13),
                    "radius": max(4.0, 6.0 * self.scale),
                }
            )

        self.max_flakes = max(90, int(width * height / 4200))
        self.flakes = [self._create_flake(initial=True) for _ in range(self.max_flakes // 2)]
        self.sparkles: list[dict] = []
        self._font = self._make_font()

    def _build_background(self) -> pygame.Surface:
        bg = pygame.Surface((self.width, self.height))
        top = (6, 12, 26)
        bottom = (24, 16, 34)
        bands = 30
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            y0 = band * self.height // bands
            y1 = (band + 1) * self.height // bands
            pygame.draw.rect(bg, color, pygame.Rect(0, y0, self.width, y1 - y0))

        # Soft snowy ground at the bottom.
        ground = [(0, self.height)]
        steps = 60
        for i in range(steps + 1):
            x = self.width * i / steps
            y = self.height * 0.9 + math.sin(i * 0.4) * self.height * 0.015
            ground.append((x, y))
        ground.append((self.width, self.height))
        pygame.draw.polygon(bg, (188, 205, 228), ground)
        return bg

    def _make_font(self):
        size = max(24, int(self.unit * 0.16))
        try:
            return pygame.font.SysFont("dejavuserif,georgia,timesnewroman", size, bold=True)
        except Exception:
            try:
                return pygame.font.Font(None, size)
            except Exception:
                return None

    def _create_flake(self, initial: bool = False) -> dict:
        return {
            "x": random.uniform(0, self.width),
            "y": random.uniform(-self.height, self.height) if initial else random.uniform(-20, -2),
            "vy": random.uniform(0.5, 1.4) * self.scale,
            "sway": random.uniform(0, math.tau),
            "sway_speed": random.uniform(0.015, 0.04),
            "radius": max(1, int(round(random.choice((1, 1, 2)) * self.scale))),
            "color": random.choice(SNOW_COLORS),
        }

    def _spawn_sparkle(self) -> None:
        if len(self.sparkles) > 60:
            return
        self.sparkles.append(
            {
                "x": random.uniform(0, self.width),
                "y": random.uniform(self.height * 0.15, self.height * 0.85),
                "life": random.randint(12, 28),
                "max_life": 28,
                "color": random.choice(LIGHT_COLORS),
            }
        )

    def update(self) -> None:
        self.time += 1.0
        for star in self.stars:
            star["phase"] += star["speed"]

        while len(self.flakes) < self.max_flakes and random.random() < 0.4:
            self.flakes.append(self._create_flake())

        for flake in self.flakes[:]:
            flake["sway"] += flake["sway_speed"]
            flake["x"] += math.sin(flake["sway"]) * 0.35 * self.scale
            flake["y"] += flake["vy"]
            if flake["y"] > self.height + 5:
                self.flakes.remove(flake)
                self.flakes.append(self._create_flake())

        if random.random() < 0.25:
            self._spawn_sparkle()
        for sparkle in self.sparkles[:]:
            sparkle["life"] -= 1
            sparkle["y"] -= 0.25 * self.scale
            if sparkle["life"] <= 0:
                self.sparkles.remove(sparkle)

    def _draw_lights(self, surface: pygame.Surface) -> None:
        # Wire.
        if len(self.lights) >= 2:
            pygame.draw.lines(
                surface,
                (35, 45, 55),
                False,
                [(int(l["x"]), int(l["y"])) for l in self.lights],
                max(1, int(round(self.scale))),
            )
        for light in self.lights:
            pulse = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(self.time * light["speed"] * 2 + light["phase"]))
            r, g, b = light["color"]
            x, y, radius = int(light["x"]), int(light["y"]), int(light["radius"])
            # Soft glow rings.
            for ring in (3, 2, 1):
                gr = radius + ring * max(1, int(2 * self.scale))
                rf = pulse / ring
                glow = (int(r * rf * 0.45), int(g * rf * 0.45), int(b * rf * 0.45))
                if glow != (0, 0, 0):
                    pygame.draw.circle(surface, glow, (x, y), gr)
            lit = (int(r * (0.45 + 0.55 * pulse)), int(g * (0.45 + 0.55 * pulse)), int(b * (0.45 + 0.55 * pulse)))
            pygame.draw.circle(surface, lit, (x, y), radius)
            pygame.draw.circle(surface, (255, 255, 255), (x - radius // 3, y - radius // 3), max(1, radius // 3))

    def _draw_greeting(self, surface: pygame.Surface) -> None:
        font = self._font
        if font is None:
            return
        text = "Merry Christmas"
        pulse = 0.5 + 0.5 * math.sin(self.time * 0.045)
        main_color = (255, int(215 + 30 * pulse), int(150 + 50 * pulse))
        glow_color = (int(120 + 60 * pulse), 25, 20)
        main = font.render(text, True, main_color)
        glow = font.render(text, True, glow_color)
        if main.get_width() > self.width * 0.9:
            scale = (self.width * 0.9) / main.get_width()
            main = pygame.transform.smoothscale(main, (int(main.get_width() * scale), int(main.get_height() * scale)))
            glow = pygame.transform.smoothscale(glow, (int(glow.get_width() * scale), int(glow.get_height() * scale)))
        x = (self.width - main.get_width()) // 2
        y = int(self.height * 0.43) - main.get_height() // 2
        # Layered glow / shadow.
        for dx, dy in ((-4, 3), (4, 3), (0, 5), (0, 0)):
            surface.blit(glow, (x + dx, y + dy))
        surface.blit(main, (x, y))

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))

        for star in self.stars:
            b = int(255 * (0.5 + 0.5 * math.sin(star["phase"])))
            pygame.draw.circle(surface, (b, b, min(255, b + 25)), (int(star["x"]), int(star["y"])), star["size"])

        self._draw_lights(surface)
        self._draw_greeting(surface)

        for flake in self.flakes:
            pygame.draw.circle(
                surface,
                flake["color"],
                (int(flake["x"]), int(flake["y"])),
                flake["radius"],
            )

        for sparkle in self.sparkles:
            fade = sparkle["life"] / sparkle["max_life"]
            r, g, b = sparkle["color"]
            color = (int(r * fade), int(g * fade), int(b * fade))
            x, y = int(sparkle["x"]), int(sparkle["y"])
            size = max(1, int(round(2 * self.scale)))
            pygame.draw.circle(surface, color, (x, y), size)
            # Little cross sparkle.
            if fade > 0.5:
                pygame.draw.line(surface, color, (x - size * 2, y), (x + size * 2, y), 1)
                pygame.draw.line(surface, color, (x, y - size * 2), (x, y + size * 2), 1)
