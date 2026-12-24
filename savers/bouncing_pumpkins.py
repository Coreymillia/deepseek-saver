#!/usr/bin/env python3
"""Bouncing Pumpkins screensaver.

Jack-o'-lanterns bounce around the screen with glowing faces, ember trails,
and bursts of sparks on every wall bounce.
"""

from __future__ import annotations

import math
import random

import pygame

PUMPKIN_COLORS = [
    ((255, 140, 30), (255, 190, 80), (190, 80, 10)),   # Classic orange
    ((235, 95, 25), (255, 150, 60), (160, 55, 8)),     # Deep orange
    ((255, 165, 45), (255, 210, 110), (200, 105, 15)), # Bright orange
    ((200, 110, 35), (240, 160, 75), (140, 65, 15)),   # Muted gold
]
GLOW_COLORS = [(255, 205, 80), (255, 175, 50), (255, 225, 130), (255, 150, 40)]


class BouncingPumpkins:
    """Bouncing jack-o'-lanterns with trails, embers, and spooky glow."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)
        self.max_trail_length = 14
        self.time = 0.0

        self.bg = self._build_background()
        self.pumpkins = [self._create_pumpkin() for _ in range(8)]
        self.sparkles: list[dict] = []

    def _build_background(self) -> pygame.Surface:
        bg = pygame.Surface((self.width, self.height))
        top = (10, 6, 22)
        bottom = (30, 12, 26)
        bands = 30
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            y0 = band * self.height // bands
            y1 = (band + 1) * self.height // bands
            pygame.draw.rect(bg, color, pygame.Rect(0, y0, self.width, y1 - y0))

        # Faint moon and distant ground.
        mx, my = int(self.width * 0.84), int(self.height * 0.16)
        mr = max(16, int(self.unit * 0.07))
        for i in range(5, 0, -1):
            shade = 18 + i * 3
            pygame.draw.circle(bg, (shade, shade, shade + 14), (mx, my), mr + i * max(3, int(5 * self.scale)))
        pygame.draw.circle(bg, (220, 215, 190), (mx, my), mr)
        pygame.draw.circle(bg, (180, 175, 155), (mx - mr // 4, my - mr // 4), max(1, mr // 5))
        pygame.draw.rect(bg, (22, 10, 18), pygame.Rect(0, int(self.height * 0.93), self.width, int(self.height * 0.07)))
        return bg

    def _create_pumpkin(self) -> dict:
        radius = random.uniform(20.0, 38.0) * self.scale
        speed = random.uniform(2.0, 5.5) * self.scale
        angle = random.uniform(0.0, math.tau)
        colors = random.choice(PUMPKIN_COLORS)
        return {
            "x": random.uniform(radius, max(radius, self.width - radius)),
            "y": random.uniform(radius, max(radius, self.height - radius)),
            "vx": math.cos(angle) * speed,
            "vy": math.sin(angle) * speed,
            "radius": radius,
            "angle": random.uniform(-0.2, 0.2),
            "spin": random.uniform(-0.025, 0.025),
            "body": colors[0],
            "hi": colors[1],
            "dark": colors[2],
            "glow": random.choice(GLOW_COLORS),
            "trail": [],
            "bounces": 0,
            "flicker": random.uniform(0, math.tau),
            "glow_phase": random.uniform(0, math.tau),
            "blink_timer": random.randint(60, 220),
        }

    def _burst(self, pumpkin: dict) -> None:
        for _ in range(7):
            self.sparkles.append(
                {
                    "x": pumpkin["x"] + random.uniform(-6, 6) * self.scale,
                    "y": pumpkin["y"] + random.uniform(-6, 6) * self.scale,
                    "vx": random.uniform(-2.0, 2.0) * self.scale,
                    "vy": random.uniform(-2.4, 0.8) * self.scale,
                    "life": random.randint(14, 30),
                    "max_life": 30,
                    "color": random.choice(GLOW_COLORS),
                }
            )
        if len(self.sparkles) > 260:
            self.sparkles = self.sparkles[-260:]

    def update(self) -> None:
        self.time += 1.0
        for p in self.pumpkins:
            p["trail"].append((int(p["x"]), int(p["y"])))
            if len(p["trail"]) > self.max_trail_length:
                p["trail"].pop(0)

            p["x"] += p["vx"]
            p["y"] += p["vy"]
            p["angle"] += p["spin"]
            p["flicker"] += random.uniform(0.05, 0.14)
            p["glow_phase"] += 0.08
            p["blink_timer"] -= 1
            if p["blink_timer"] <= 0:
                p["blink_timer"] = random.randint(90, 260)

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
                p["bounces"] += 1
                p["spin"] = random.uniform(-0.03, 0.03)
                self._burst(p)

        for s in self.sparkles[:]:
            s["life"] -= 1
            s["x"] += s["vx"]
            s["y"] += s["vy"]
            s["vy"] += 0.08 * self.scale
            if s["life"] <= 0:
                self.sparkles.remove(s)

    def _rot(self, x: float, y: float, cx: float, cy: float, angle: float):
        ca, sa = math.cos(angle), math.sin(angle)
        dx, dy = x - cx, y - cy
        return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)

    def _draw_pumpkin(self, surface: pygame.Surface, p: dict) -> None:
        cx, cy, R = p["x"], p["y"], p["radius"]
        angle = p["angle"]
        glow = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(p["glow_phase"]))
        flick = 0.85 + 0.15 * math.sin(p["flicker"] * 3.0)

        # Outer glow ring.
        for i in range(3, 0, -1):
            gr = R * (1.0 + i * 0.13)
            shade = glow / (i + 1.0)
            gcol = (int(p["glow"][0] * shade * 0.35), int(p["glow"][1] * shade * 0.3), int(p["glow"][2] * shade * 0.12))
            if gcol != (0, 0, 0):
                pts = []
                for k in range(26):
                    a = math.tau * k / 26
                    lx, ly = math.cos(a) * gr, math.sin(a) * gr * 0.86
                    pts.append(self._rot(cx + lx, cy + ly, cx, cy, 0))
                pygame.draw.polygon(surface, gcol, pts)

        # Pumpkin body: scalloped outline (alternating lobe bulge).
        lobes = 5
        body_pts = []
        for k in range(64):
            a = math.tau * k / 64
            bulge = 1.0 + 0.075 * abs(math.sin(a * lobes / 2.0))
            lx = math.cos(a) * R * bulge
            ly = math.sin(a) * R * 0.84 * bulge
            body_pts.append(self._rot(cx + lx, cy + ly, cx, cy, angle))
        pygame.draw.polygon(surface, p["body"], body_pts)

        # Ribs.
        for rib in (-0.45, 0.0, 0.45):
            pts = []
            for k in range(16):
                t = -1.0 + 2.0 * k / 15
                lx = rib * R + math.sin(t * math.pi) * rib * 0.25 * R / max(1.0, R)
                lx = rib * R
                ly = t * R * 0.78
                # Slight inward curve for ribs away from center.
                lx += (1.0 - t * t) * rib * R * 0.18
                pts.append(self._rot(cx + lx, cy + ly, cx, cy, angle))
            pygame.draw.lines(surface, p["dark"], False, [(int(x), int(y)) for x, y in pts], max(1, int(round(1.5 * self.scale))))
        # Highlight along upper-left.
        hi_pts = []
        for k in range(10):
            a = math.pi + 0.35 + k * 0.11
            hi_pts.append(self._rot(cx + math.cos(a) * R * 0.72, cy + math.sin(a) * R * 0.62, cx, cy, angle))
        pygame.draw.lines(surface, p["hi"], False, [(int(x), int(y)) for x, y in hi_pts], max(1, int(round(2.0 * self.scale))))

        # Stem.
        stem_pts = [
            self._rot(cx - R * 0.10, cy - R * 0.78, cx, cy, angle),
            self._rot(cx - R * 0.04, cy - R * 1.06, cx, cy, angle),
            self._rot(cx + R * 0.07, cy - R * 1.04, cx, cy, angle),
            self._rot(cx + R * 0.11, cy - R * 0.77, cx, cy, angle),
        ]
        pygame.draw.polygon(surface, (70, 105, 40), stem_pts)

        # Jack-o'-lantern face (glows, optionally blinks).
        eye_color = (int(255 * flick), int(210 * flick), int(70 * flick))
        dark = (30, 12, 4)
        eyes_open = p["blink_timer"] > 10
        if eyes_open:
            for side in (-1, 1):
                pts = [
                    self._rot(cx + side * R * 0.48, cy - R * 0.18, cx, cy, angle),
                    self._rot(cx + side * R * 0.16, cy - R * 0.30, cx, cy, angle),
                    self._rot(cx + side * R * 0.20, cy + R * 0.06, cx, cy, angle),
                ]
                pygame.draw.polygon(surface, eye_color, pts)
                pygame.draw.polygon(surface, dark, pts, max(1, int(round(self.scale))))
        else:
            for side in (-1, 1):
                p1 = self._rot(cx + side * R * 0.46, cy - R * 0.10, cx, cy, angle)
                p2 = self._rot(cx + side * R * 0.18, cy - R * 0.10, cx, cy, angle)
                pygame.draw.line(surface, eye_color, (int(p1[0]), int(p1[1])), (int(p2[0]), int(p2[1])), max(2, int(round(2.5 * self.scale))))

        # Nose.
        nose = [
            self._rot(cx, cy - R * 0.02, cx, cy, angle),
            self._rot(cx - R * 0.10, cy + R * 0.16, cx, cy, angle),
            self._rot(cx + R * 0.10, cy + R * 0.16, cx, cy, angle),
        ]
        pygame.draw.polygon(surface, eye_color, nose)

        # Jagged grin.
        mouth = []
        mouth_top = []
        steps = 8
        for i in range(steps + 1):
            t = i / steps
            lx = (t - 0.5) * R * 1.25
            curve = math.sin(t * math.pi) * R * 0.16
            ly_top = R * 0.34 + curve
            ly_bot = ly_top + R * (0.14 if i % 2 == 0 else 0.25)
            mouth_top.append(self._rot(cx + lx, cy + ly_top, cx, cy, angle))
            mouth.append(self._rot(cx + lx, cy + ly_bot, cx, cy, angle))
        grin = mouth_top + list(reversed(mouth))
        pygame.draw.polygon(surface, eye_color, grin)
        pygame.draw.polygon(surface, dark, grin, max(1, int(round(self.scale))))

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))

        # Ember trails.
        for p in self.pumpkins:
            trail = p["trail"]
            if not trail:
                continue
            r, g, b = p["glow"]
            count = len(trail)
            for i, (tx, ty) in enumerate(trail[:-1]):
                fade = (i / max(1, count)) * 0.42
                color = (int(r * fade), int(g * fade * 0.65), int(b * fade * 0.25))
                size = max(1, int(p["radius"] * fade * 0.5))
                pygame.draw.circle(surface, color, (tx, ty), size)

        # Sparks.
        for s in self.sparkles:
            fade = s["life"] / s["max_life"]
            r, g, b = s["color"]
            color = (int(r * fade), int(g * fade), int(b * fade))
            size = max(1, int(round((1.5 + 1.5 * fade) * self.scale)))
            pygame.draw.circle(surface, color, (int(s["x"]), int(s["y"])), size)

        for p in self.pumpkins:
            self._draw_pumpkin(surface, p)
