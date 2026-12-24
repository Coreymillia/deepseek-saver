#!/usr/bin/env python3
"""Haunted House screensaver.

A moonlit Halloween scene: a crooked haunted house on a hill with flickering
windows, a dead tree, drifting fog, and bats circling the moon.
"""

from __future__ import annotations

import math
import random

import pygame


class HauntedHouse:
    """Moonlit haunted house with flickering windows, fog, and bats."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)
        self.time = 0.0

        self.moon = {
            "x": width * 0.22,
            "y": height * 0.22,
            "radius": max(26.0, self.unit * 0.11),
        }
        self.stars = [
            {
                "x": random.uniform(0, width),
                "y": random.uniform(0, height * 0.6),
                "size": random.choice((1, 1, 2)),
                "phase": random.uniform(0, math.tau),
                "speed": random.uniform(0.015, 0.06),
            }
            for _ in range(max(40, int(width * height / 11000)))
        ]

        self.windows = [
            {"x": 0.50, "y": 0.53, "w": 0.045, "h": 0.085, "phase": random.uniform(0, 6.28)},
            {"x": 0.565, "y": 0.53, "w": 0.045, "h": 0.085, "phase": random.uniform(0, 6.28)},
            {"x": 0.50, "y": 0.67, "w": 0.045, "h": 0.085, "phase": random.uniform(0, 6.28)},
            {"x": 0.565, "y": 0.67, "w": 0.045, "h": 0.085, "phase": random.uniform(0, 6.28)},
            {"x": 0.655, "y": 0.57, "w": 0.037, "h": 0.07, "phase": random.uniform(0, 6.28)},
            {"x": 0.655, "y": 0.40, "w": 0.030, "h": 0.058, "phase": random.uniform(0, 6.28)},
        ]

        self.bats = [self._create_bat() for _ in range(5)]
        self.fog_bands = [
            {
                "x": random.uniform(-width * 0.3, width),
                "y": random.uniform(height * 0.72, height * 0.94),
                "w": random.uniform(width * 0.35, width * 0.75),
                "h": random.uniform(height * 0.035, height * 0.075),
                "speed": random.uniform(0.15, 0.55) * self.scale,
                "alpha": random.randint(16, 34),
            }
            for _ in range(7)
        ]

        self.bg = self._build_background()
        self.fog_layer = pygame.Surface((width, height), pygame.SRCALPHA)

    def _create_bat(self) -> dict:
        return {
            "x": random.uniform(0, self.width),
            "y": random.uniform(self.height * 0.12, self.height * 0.55),
            "speed": random.uniform(1.0, 2.4) * self.scale,
            "dir": random.choice((-1, 1)),
            "flap": random.uniform(0, math.tau),
            "flap_speed": random.uniform(0.22, 0.38),
            "size": random.uniform(5.0, 10.0) * self.scale,
            "bob": random.uniform(0, math.tau),
        }

    def _build_background(self) -> pygame.Surface:
        bg = pygame.Surface((self.width, self.height))
        top = (5, 6, 18)
        bottom = (22, 14, 38)
        bands = 32
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            y0 = band * self.height // bands
            y1 = (band + 1) * self.height // bands
            pygame.draw.rect(bg, color, pygame.Rect(0, y0, self.width, y1 - y0))

        W, H = self.width, self.height

        # Moon with halo.
        mx, my, mr = int(self.moon["x"]), int(self.moon["y"]), int(self.moon["radius"])
        for i in range(6, 0, -1):
            shade = 12 + i * 3
            pygame.draw.circle(bg, (shade, shade + 2, shade + 14), (mx, my), mr + i * max(3, int(5 * self.scale)))
        pygame.draw.circle(bg, (235, 232, 210), (mx, my), mr)
        pygame.draw.circle(bg, (205, 202, 184), (mx - mr // 4, my - mr // 5), max(2, mr // 5))
        pygame.draw.circle(bg, (215, 212, 194), (mx + mr // 3, my + mr // 4), max(1, mr // 7))

        # Distant hills.
        for base, amp, freq, phase, color in (
            (0.78, 0.06, 1.3, 0.5, (18, 16, 34)),
            (0.85, 0.05, 2.0, 2.1, (12, 11, 24)),
        ):
            pts = [(0, H)]
            for i in range(81):
                x = W * i / 80
                t = x / max(1, W)
                y = H * base - H * amp * math.sin(t * math.pi * freq + phase)
                pts.append((x, y))
            pts.append((W, H))
            pygame.draw.polygon(bg, color, pts)

        # Haunted house silhouette on the right-center hill.
        hx, hy = W * 0.57, H * 0.86  # base center
        house_color = (8, 7, 14)
        # Main body.
        body = [
            (hx - W * 0.105, hy),
            (hx - W * 0.10, hy - H * 0.27),
            (hx + W * 0.095, hy - H * 0.27),
            (hx + W * 0.105, hy),
        ]
        pygame.draw.polygon(bg, house_color, body)
        # Crooked roof.
        roof = [
            (hx - W * 0.135, hy - H * 0.265),
            (hx - W * 0.02, hy - H * 0.47),
            (hx + W * 0.05, hy - H * 0.40),
            (hx + W * 0.13, hy - H * 0.265),
        ]
        pygame.draw.polygon(bg, house_color, roof)
        # Moonlit rim on the left-facing roof and wall.
        rim_color = (58, 62, 92)
        rim_w = max(1, int(round(self.scale)))
        pygame.draw.lines(bg, rim_color, False, [(int(roof[0][0]), int(roof[0][1])), (int(roof[1][0]), int(roof[1][1])), (int(roof[2][0]), int(roof[2][1]))], rim_w)
        pygame.draw.line(bg, rim_color, (int(hx - W * 0.10), int(hy - H * 0.27)), (int(hx - W * 0.105), int(hy)), rim_w)
        # Side tower.
        tower = [
            (hx + W * 0.085, hy),
            (hx + W * 0.088, hy - H * 0.38),
            (hx + W * 0.165, hy - H * 0.38),
            (hx + W * 0.168, hy),
        ]
        pygame.draw.polygon(bg, house_color, tower)
        tower_roof = [
            (hx + W * 0.075, hy - H * 0.375),
            (hx + W * 0.108, hy - H * 0.49),
            (hx + W * 0.145, hy - H * 0.43),
            (hx + W * 0.178, hy - H * 0.375),
        ]
        pygame.draw.polygon(bg, house_color, tower_roof)
        pygame.draw.line(bg, rim_color, (int(tower_roof[0][0]), int(tower_roof[0][1])), (int(tower_roof[1][0]), int(tower_roof[1][1])), rim_w)
        # Chimney.
        pygame.draw.polygon(
            bg,
            house_color,
            [
                (hx - W * 0.075, hy - H * 0.39),
                (hx - W * 0.072, hy - H * 0.52),
                (hx - W * 0.045, hy - H * 0.52),
                (hx - W * 0.043, hy - H * 0.42),
            ],
        )
        # Porch and broken fence.
        pygame.draw.polygon(
            bg,
            house_color,
            [
                (hx - W * 0.145, hy - H * 0.01),
                (hx - W * 0.12, hy - H * 0.13),
                (hx - W * 0.10, hy - H * 0.01),
            ],
        )
        # Door.
        pygame.draw.rect(
            bg,
            (4, 4, 8),
            pygame.Rect(int(hx - W * 0.012), int(hy - H * 0.14), max(4, int(W * 0.03)), max(6, int(H * 0.14))),
        )

        # Dead tree on the left.
        self._draw_dead_tree(bg, W * 0.16, H * 0.9, H * 0.36, W)

        # Fence posts along the hill.
        fence_y = hy + H * 0.02
        for i in range(12):
            fx = hx - W * 0.16 + i * W * 0.028
            if random.random() < 0.25:
                continue
            top = fence_y - H * random.uniform(0.035, 0.055)
            pygame.draw.line(
                bg, (10, 9, 16), (int(fx), int(fence_y)), (int(fx), int(top)), max(1, int(round(1.5 * self.scale)))
            )
        pygame.draw.line(
            bg, (10, 9, 16), (int(hx - W * 0.16), int(fence_y - H * 0.03)), (int(hx + W * 0.16), int(fence_y - H * 0.025)), max(1, int(round(self.scale)))
        )

        return bg

    def _draw_dead_tree(self, surface: pygame.Surface, x: float, y: float, height: float, W: int) -> None:
        color = (7, 6, 12)
        width_px = max(2, int(round(4 * self.scale)))

        def branch(bx, by, length, angle, depth, thickness):
            if depth <= 0 or length < 3:
                return
            ex = bx + math.cos(angle) * length
            ey = by + math.sin(angle) * length
            pygame.draw.line(surface, color, (int(bx), int(by)), (int(ex), int(ey)), max(1, thickness))
            spread = 0.5 + random.uniform(-0.12, 0.12)
            branch(ex, ey, length * random.uniform(0.62, 0.78), angle - spread, depth - 1, max(1, thickness - 1))
            branch(ex, ey, length * random.uniform(0.6, 0.76), angle + spread, depth - 1, max(1, thickness - 1))

        # Trunk curve.
        tx, ty = x, y
        segments = 4
        for i in range(segments):
            nx = tx + W * 0.012 * (1 if i % 2 == 0 else 0.4)
            ny = ty - height / segments
            pygame.draw.line(surface, color, (int(tx), int(ty)), (int(nx), int(ny)), width_px + (segments - i))
            tx, ty = nx, ny
        branch(tx, ty, height * 0.32, -math.pi / 2 - 0.5, 4, max(1, width_px - 1))
        branch(tx, ty, height * 0.3, -math.pi / 2 + 0.55, 4, max(1, width_px - 1))

    def update(self) -> None:
        self.time += 1.0
        for star in self.stars:
            star["phase"] += star["speed"]

        for bat in self.bats:
            bat["x"] += bat["speed"] * bat["dir"]
            bat["bob"] += 0.06
            bat["flap"] += bat["flap_speed"]
            if bat["dir"] > 0 and bat["x"] > self.width + 30:
                bat["x"] = -30
                bat["y"] = random.uniform(self.height * 0.12, self.height * 0.55)
            elif bat["dir"] < 0 and bat["x"] < -30:
                bat["x"] = self.width + 30
                bat["y"] = random.uniform(self.height * 0.12, self.height * 0.55)

        for band in self.fog_bands:
            band["x"] += band["speed"]
            if band["x"] > self.width + band["w"] * 0.5:
                band["x"] = -band["w"]

    def _draw_bat(self, surface: pygame.Surface, bat: dict) -> None:
        x = int(bat["x"])
        y = int(bat["y"] + math.sin(bat["bob"]) * 8 * self.scale)
        size = bat["size"]
        flap = math.sin(bat["flap"])
        wing = size * (0.45 + 0.55 * abs(flap))
        sign = 1 if flap >= 0 else -1
        color = (6, 5, 10)
        # Body.
        pygame.draw.ellipse(surface, color, pygame.Rect(x - max(2, int(size * 0.22)), y - max(2, int(size * 0.25)), max(3, int(size * 0.44)), max(3, int(size * 0.5))))
        # Wings (two scalloped triangles per side).
        for side in (-1, 1):
            pts = [
                (x, y),
                (x + side * wing, y - size * 0.35 * sign),
                (x + side * wing * 0.72, y + size * 0.18 * sign),
                (x + side * wing * 1.05, y + size * 0.28 * sign),
                (x + side * wing * 0.45, y + size * 0.30 * sign),
            ]
            pygame.draw.polygon(surface, color, [(int(px), int(py)) for px, py in pts])

    def _draw_window(self, surface: pygame.Surface, win: dict) -> None:
        W, H = self.width, self.height
        rw = max(3, int(win["w"] * W))
        rh = max(4, int(win["h"] * H))
        x = int(win["x"] * W)
        y = int(win["y"] * H)
        rect = pygame.Rect(x, y, rw, rh)
        flicker = 0.7 + 0.18 * math.sin(self.time * 0.11 + win["phase"]) + 0.12 * math.sin(self.time * 0.37 + win["phase"] * 2.0)
        if random.random() < 0.01:
            flicker *= 0.35
        flicker = max(0.15, min(1.0, flicker))
        glow_alpha = int(28 * flicker)
        glow = pygame.Surface((rw * 3, rh * 3), pygame.SRCALPHA)
        pygame.draw.ellipse(glow, (255, 170, 60, glow_alpha), glow.get_rect())
        surface.blit(glow, (x - rw, y - rh))
        color = (int(255 * flicker), int(190 * flicker), int(70 * flicker))
        pygame.draw.rect(surface, color, rect)
        # Window panes.
        pane_color = (20, 10, 4)
        pygame.draw.line(surface, pane_color, (x + rw // 2, y), (x + rw // 2, y + rh), max(1, int(round(self.scale))))
        pygame.draw.line(surface, pane_color, (x, y + rh // 2), (x + rw, y + rh // 2), max(1, int(round(self.scale))))
        pygame.draw.rect(surface, pane_color, rect, max(1, int(round(1.5 * self.scale))))

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))

        # Stars.
        for star in self.stars:
            b = int(230 * (0.45 + 0.55 * math.sin(star["phase"])))
            b = max(0, b)
            pygame.draw.circle(surface, (b, b, min(255, b + 20)), (int(star["x"]), int(star["y"])), star["size"])

        # Flickering windows.
        for win in self.windows:
            self._draw_window(surface, win)

        # Bats.
        for bat in sorted(self.bats, key=lambda b: b["size"]):
            self._draw_bat(surface, bat)

        # Drifting translucent fog.
        self.fog_layer.fill((0, 0, 0, 0))
        for band in self.fog_bands:
            rect = pygame.Rect(int(band["x"]), int(band["y"]), int(band["w"]), int(band["h"]))
            pygame.draw.ellipse(self.fog_layer, (165, 175, 195, band["alpha"]), rect)
        surface.blit(self.fog_layer, (0, 0))
