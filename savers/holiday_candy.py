#!/usr/bin/env python3
"""Holiday Candy screensaver.

Bouncing candies — peppermints and wrapped sweets — with trails and sparkles,
plus a glowing 'Happy Holidays' greeting.
"""

from __future__ import annotations

import math
import random

import pygame

CANDY_SCHEMES = [
    ((220, 35, 45), (255, 245, 240)),   # Peppermint red / white
    ((30, 150, 75), (250, 250, 240)),   # Holly green / white
    ((240, 180, 40), (150, 45, 120)),   # Gold / plum
    ((215, 40, 120), (255, 235, 245)),  # Pink / white
    ((45, 130, 220), (255, 255, 255)),  # Blue / white
]
SPARKLE_COLORS = [(255, 220, 120), (255, 255, 255), (255, 110, 110), (120, 235, 140)]


class HolidayCandy:
    """Bouncing candy pieces with candy-cane colors and a holiday greeting."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)
        self.max_trail_length = 12
        self.time = 0.0

        self.bg = self._build_background()
        self.candies = [self._create_candy() for _ in range(11)]
        self.sparkles: list[dict] = []
        self._font = self._make_font()

    def _build_background(self) -> pygame.Surface:
        bg = pygame.Surface((self.width, self.height))
        top = (28, 8, 16)
        bottom = (9, 22, 16)
        bands = 30
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            y0 = band * self.height // bands
            y1 = (band + 1) * self.height // bands
            pygame.draw.rect(bg, color, pygame.Rect(0, y0, self.width, y1 - y0))

        # Subtle candy-cane stripes in the corners.
        stripe_color = (46, 14, 22)
        step = max(28, int(40 * self.scale))
        for offset in range(-self.height, self.width + self.height, step * 2):
            pygame.draw.polygon(
                bg,
                stripe_color,
                [(offset, 0), (offset + step // 2, 0), (offset + step // 2 - self.height, self.height), (offset - self.height, self.height)],
            )
        return bg

    def _make_font(self):
        size = max(22, int(self.unit * 0.13))
        try:
            return pygame.font.SysFont("dejavuserif,georgia,timesnewroman", size, bold=True)
        except Exception:
            try:
                return pygame.font.Font(None, size)
            except Exception:
                return None

    def _create_candy(self) -> dict:
        radius = random.uniform(11.0, 26.0) * self.scale
        speed = random.uniform(2.2, 6.5) * self.scale
        angle = random.uniform(0.0, math.tau)
        scheme = random.choice(CANDY_SCHEMES)
        return {
            "x": random.uniform(radius, max(radius, self.width - radius)),
            "y": random.uniform(radius, max(radius, self.height - radius)),
            "vx": math.cos(angle) * speed,
            "vy": math.sin(angle) * speed,
            "radius": radius,
            "kind": random.choice(("peppermint", "wrapped")),
            "color": scheme[0],
            "accent": scheme[1],
            "angle": random.uniform(0, math.tau),
            "spin": random.uniform(-0.08, 0.08),
            "trail": [],
            "bounces": 0,
            "glow_phase": random.uniform(0, math.tau),
        }

    def _sparkles_for(self, candy: dict) -> None:
        for _ in range(5):
            self.sparkles.append(
                {
                    "x": candy["x"] + random.uniform(-8, 8) * self.scale,
                    "y": candy["y"] + random.uniform(-8, 8) * self.scale,
                    "vx": random.uniform(-1.2, 1.2) * self.scale,
                    "vy": random.uniform(-1.5, 0.5) * self.scale,
                    "life": random.randint(12, 24),
                    "max_life": 24,
                    "color": random.choice(SPARKLE_COLORS),
                }
            )
        if len(self.sparkles) > 220:
            self.sparkles = self.sparkles[-220:]

    def update(self) -> None:
        self.time += 1.0
        for candy in self.candies:
            candy["trail"].append((int(candy["x"]), int(candy["y"])))
            if len(candy["trail"]) > self.max_trail_length:
                candy["trail"].pop(0)

            candy["x"] += candy["vx"]
            candy["y"] += candy["vy"]
            candy["angle"] += candy["spin"]
            candy["glow_phase"] += 0.09

            r = candy["radius"]
            bounced = False
            if candy["x"] - r <= 0:
                candy["x"] = r
                candy["vx"] = abs(candy["vx"])
                bounced = True
            elif candy["x"] + r >= self.width:
                candy["x"] = self.width - r
                candy["vx"] = -abs(candy["vx"])
                bounced = True
            if candy["y"] - r <= 0:
                candy["y"] = r
                candy["vy"] = abs(candy["vy"])
                bounced = True
            elif candy["y"] + r >= self.height:
                candy["y"] = self.height - r
                candy["vy"] = -abs(candy["vy"])
                bounced = True
            if bounced:
                candy["bounces"] += 1
                self._sparkles_for(candy)
                # Recolor every few bounces, like a fresh candy.
                if candy["bounces"] % 14 == 0:
                    scheme = random.choice(CANDY_SCHEMES)
                    candy["color"], candy["accent"] = scheme
                    candy["kind"] = random.choice(("peppermint", "wrapped"))

        for sparkle in self.sparkles[:]:
            sparkle["life"] -= 1
            sparkle["x"] += sparkle["vx"]
            sparkle["y"] += sparkle["vy"]
            sparkle["vy"] += 0.06 * self.scale
            if sparkle["life"] <= 0:
                self.sparkles.remove(sparkle)

    def _draw_peppermint(self, surface: pygame.Surface, candy: dict) -> None:
        x, y = int(candy["x"]), int(candy["y"])
        radius = max(1, int(candy["radius"]))
        pygame.draw.circle(surface, candy["accent"], (x, y), radius)
        # Swirling red wedges (rotating with the candy).
        wedges = 6
        step = math.tau / wedges
        inner = radius * 0.12
        for i in range(wedges):
            a0 = candy["angle"] + i * step
            a1 = a0 + step * 0.48
            pts = [
                (x + math.cos(a0) * radius, y + math.sin(a0) * radius),
                (x + math.cos((a0 + a1) / 2) * radius * 0.72, y + math.sin((a0 + a1) / 2) * radius * 0.72),
                (x + math.cos(a1) * radius, y + math.sin(a1) * radius),
                (x + math.cos(a1) * inner, y + math.sin(a1) * inner),
                (x + math.cos(a0) * inner, y + math.sin(a0) * inner),
            ]
            pygame.draw.polygon(surface, candy["color"], pts)
        pygame.draw.circle(surface, candy["accent"], (x, y), max(1, int(radius * 0.18)))
        pygame.draw.circle(surface, (255, 255, 255), (x, y), radius, max(1, int(round(self.scale))))

    def _draw_wrapped(self, surface: pygame.Surface, candy: dict) -> None:
        x, y = int(candy["x"]), int(candy["y"])
        radius = max(1, int(candy["radius"]))
        ca, sa = math.cos(candy["angle"]), math.sin(candy["angle"])
        # Wrapper ends (triangles) opposite each other along the candy axis.
        for direction in (-1, 1):
            tip_x = x + ca * radius * 1.55 * direction
            tip_y = y + sa * radius * 1.55 * direction
            base_x = x + ca * radius * 0.85 * direction
            base_y = y + sa * radius * 0.85 * direction
            perp_x, perp_y = -sa * radius * 0.55, ca * radius * 0.55
            pts = [
                (tip_x, tip_y),
                (base_x + perp_x, base_y + perp_y),
                (base_x - perp_x, base_y - perp_y),
            ]
            pygame.draw.polygon(surface, candy["accent"], pts)
            pygame.draw.polygon(surface, candy["color"], pts, max(1, int(round(self.scale))))
        # Candy body: rotated oval approximated by polygon.
        body = []
        for i in range(20):
            a = math.tau * i / 20
            lx, ly = math.cos(a) * radius * 0.95, math.sin(a) * radius * 0.62
            body.append((x + lx * ca - ly * sa, y + lx * sa + ly * ca))
        pygame.draw.polygon(surface, candy["accent"], body)
        pygame.draw.polygon(surface, candy["color"], body, max(1, int(round(self.scale))))
        # Stripe across the middle.
        for frac in (-0.35, 0.0, 0.35):
            ox, oy = ca * radius * frac, sa * radius * frac
            half = radius * 0.55
            p1 = (x + ox - (-sa) * half, y + oy - ca * half)
            p2 = (x + ox + (-sa) * half, y + oy + ca * half)
            pygame.draw.line(surface, candy["color"], (int(p1[0]), int(p1[1])), (int(p2[0]), int(p2[1])), max(1, int(round(1.5 * self.scale))))
        # Highlight.
        pygame.draw.circle(
            surface,
            (255, 255, 255),
            (int(x - ca * radius * 0.3 - sa * radius * 0.25), int(y - sa * radius * 0.3 + ca * radius * 0.25)),
            max(1, radius // 5),
        )

    def _draw_greeting(self, surface: pygame.Surface) -> None:
        font = self._font
        if font is None:
            return
        text = "Happy Holidays"
        pulse = 0.5 + 0.5 * math.sin(self.time * 0.05)
        main_color = (255, int(228 + 20 * pulse), int(150 + 45 * pulse))
        shadow_color = (120, 20, 28)
        main = font.render(text, True, main_color)
        shadow = font.render(text, True, shadow_color)
        if main.get_width() > self.width * 0.82:
            scale = (self.width * 0.82) / main.get_width()
            size = (int(main.get_width() * scale), int(main.get_height() * scale))
            main = pygame.transform.smoothscale(main, size)
            shadow = pygame.transform.smoothscale(shadow, size)
        x = (self.width - main.get_width()) // 2
        y = int(self.height * 0.45) - main.get_height() // 2
        for dx, dy in ((-3, 3), (3, 3), (0, 4)):
            surface.blit(shadow, (x + dx, y + dy))
        surface.blit(main, (x, y))

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))

        self._draw_greeting(surface)

        # Fading trails.
        for candy in self.candies:
            trail = candy["trail"]
            if not trail:
                continue
            r, g, b = candy["color"]
            count = len(trail)
            for i, (tx, ty) in enumerate(trail[:-1]):
                fade = (i / max(1, count)) * 0.45
                color = (int(r * fade), int(g * fade), int(b * fade))
                size = max(1, int(candy["radius"] * fade * 0.55))
                pygame.draw.circle(surface, color, (tx, ty), size)

        for sparkle in self.sparkles:
            fade = sparkle["life"] / sparkle["max_life"]
            r, g, b = sparkle["color"]
            color = (int(r * fade), int(g * fade), int(b * fade))
            pygame.draw.circle(surface, color, (int(sparkle["x"]), int(sparkle["y"])), max(1, int(round(2 * self.scale))))

        # Soft glow rings under candies.
        for candy in self.candies:
            glow = 0.4 + 0.6 * (0.5 + 0.5 * math.sin(candy["glow_phase"]))
            x, y = int(candy["x"]), int(candy["y"])
            radius = max(1, int(candy["radius"]))
            r, g, b = candy["color"]
            ring_color = (int(r * glow * 0.28), int(g * glow * 0.28), int(b * glow * 0.28))
            if ring_color != (0, 0, 0):
                pygame.draw.circle(surface, ring_color, (x, y), radius + max(2, int(3 * self.scale)))

        for candy in self.candies:
            if candy["kind"] == "peppermint":
                self._draw_peppermint(surface, candy)
            else:
                self._draw_wrapped(surface, candy)
