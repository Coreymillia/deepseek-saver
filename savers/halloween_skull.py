#!/usr/bin/env python3
"""Happy Halloween Skull screensaver.

A glowing stylized skull with pulsing eye sockets, drifting mist, rising
embers, and a flickering 'Happy Halloween' greeting.
"""

from __future__ import annotations

import math
import random

import pygame


class HalloweenSkull:
    """Glowing skull with 'Happy Halloween' greeting and spooky effects."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)
        self.time = 0.0

        self.bg = self._build_background()
        self._font = self._make_font()

        self.skull_cx = width * 0.5
        self.skull_cy = height * 0.43
        self.skull_r = min(width * 0.16, height * 0.26)

        self.embers = [
            {
                "x": random.uniform(0, width),
                "y": random.uniform(0, height),
                "vy": -random.uniform(0.3, 1.2) * self.scale,
                "vx": random.uniform(-0.25, 0.25) * self.scale,
                "size": max(1, int(round(random.choice((1, 1, 2)) * self.scale))),
                "phase": random.uniform(0, math.tau),
                "color": random.choice(((255, 140, 40), (255, 90, 40), (255, 190, 80), (160, 230, 120))),
            }
            for _ in range(max(40, int(width * height / 11000)))
        ]

        self.fog_bands = [
            {
                "x": random.uniform(-width * 0.3, width),
                "y": random.uniform(height * 0.68, height * 0.95),
                "w": random.uniform(width * 0.35, width * 0.75),
                "h": random.uniform(height * 0.04, height * 0.09),
                "speed": random.uniform(0.12, 0.45) * self.scale,
                "alpha": random.randint(14, 30),
            }
            for _ in range(7)
        ]
        self.fog_layer = pygame.Surface((width, height), pygame.SRCALPHA)
        self.glow_layer = pygame.Surface((width, height), pygame.SRCALPHA)
        self.blink = 0.0

    def _build_background(self) -> pygame.Surface:
        bg = pygame.Surface((self.width, self.height))
        top = (5, 8, 12)
        bottom = (14, 6, 18)
        bands = 32
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            y0 = band * self.height // bands
            y1 = (band + 1) * self.height // bands
            pygame.draw.rect(bg, color, pygame.Rect(0, y0, self.width, y1 - y0))

        # Subtle vignette.
        for i in range(6):
            alpha = 14 + i * 8
            layer = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
            pygame.draw.rect(layer, (0, 0, 0, alpha), layer.get_rect(), max(1, int(self.width * 0.03)) + i * max(2, int(self.width * 0.02)))
            bg.blit(layer, (0, 0))
        return bg

    def _make_font(self):
        size = max(26, int(self.unit * 0.145))
        try:
            return pygame.font.SysFont("dejavuserif,georgia,timesnewroman", size, bold=True)
        except Exception:
            try:
                return pygame.font.Font(None, size)
            except Exception:
                return None

    def update(self) -> None:
        self.time += 1.0
        for e in self.embers:
            e["phase"] += 0.05
            e["y"] += e["vy"]
            e["x"] += e["vx"] + math.sin(e["phase"]) * 0.25 * self.scale
            if e["y"] < -5:
                e["y"] = self.height + 5
                e["x"] = random.uniform(0, self.width)
            if e["x"] < -5:
                e["x"] = self.width + 5
            elif e["x"] > self.width + 5:
                e["x"] = -5

        for band in self.fog_bands:
            band["x"] += band["speed"]
            if band["x"] > self.width + band["w"] * 0.5:
                band["x"] = -band["w"]

        # Occasional eye blink.
        if self.blink > 0:
            self.blink = max(0.0, self.blink - 0.08)
        elif random.random() < 0.008:
            self.blink = 1.0

    def _ellipse(self, surface: pygame.Surface, color, cx, cy, rx, ry, width=0):
        rect = pygame.Rect(int(cx - rx), int(cy - ry), max(2, int(rx * 2)), max(2, int(ry * 2)))
        pygame.draw.ellipse(surface, color, rect, width)

    def _draw_skull(self, surface: pygame.Surface) -> None:
        cx = self.skull_cx
        cy = self.skull_cy + math.sin(self.time * 0.035) * self.skull_r * 0.035
        R = self.skull_r

        pulse = 0.5 + 0.5 * math.sin(self.time * 0.06)
        glow_strength = 0.55 + 0.45 * pulse

        # Halo behind skull.
        self.glow_layer.fill((0, 0, 0, 0))
        for i in range(5, 0, -1):
            gr = R * (1.15 + i * 0.18)
            alpha = int((28 - i * 4) * glow_strength)
            pygame.draw.ellipse(
                self.glow_layer,
                (90, 220, 130, max(0, alpha)),
                pygame.Rect(int(cx - gr), int(cy - gr * 0.95), int(gr * 2), int(gr * 1.9)),
            )
        surface.blit(self.glow_layer, (0, 0))

        bone = (232, 228, 210)
        bone_shadow = (188, 182, 160)
        bone_dark = (120, 114, 98)
        cavity = (8, 6, 10)

        # Cranium.
        self._ellipse(surface, bone, cx, cy - R * 0.12, R * 1.0, R * 0.98)
        # Cheekbones / jaw base.
        self._ellipse(surface, bone, cx, cy + R * 0.52, R * 0.72, R * 0.56)
        # Lower jaw.
        self._ellipse(surface, bone, cx, cy + R * 0.98, R * 0.52, R * 0.32)
        # Jaw shading.
        self._ellipse(surface, bone_shadow, cx, cy + R * 0.9, R * 0.46, R * 0.22)
        self._ellipse(surface, bone, cx, cy + R * 0.9, R * 0.4, R * 0.17)

        # Temple shading.
        self._ellipse(surface, bone_shadow, cx - R * 0.72, cy + R * 0.1, R * 0.2, R * 0.36)
        self._ellipse(surface, bone_shadow, cx + R * 0.72, cy + R * 0.1, R * 0.2, R * 0.36)

        # Brow ridge shadow above the sockets.
        pygame.draw.arc(
            surface,
            bone_shadow,
            pygame.Rect(int(cx - R * 0.80), int(cy - R * 0.52), int(R * 1.6), int(R * 0.50)),
            3.35,
            6.05,
            max(2, int(R * 0.05)),
        )

        # Eye sockets.
        eye_rx, eye_ry = R * 0.30, R * 0.27
        eyes = [(-R * 0.40, cy - R * 0.0), (R * 0.40, cy - R * 0.0)]
        eye_scale = 1.0 - 0.85 * self.blink
        for ex, ey in eyes:
            self._ellipse(surface, cavity, cx + ex, ey, eye_rx, eye_ry * eye_scale)
            # Glowing pupils.
            if self.blink < 0.5:
                glow = 0.55 + 0.45 * math.sin(self.time * 0.09 + ex)
                r = max(2, int(R * 0.075))
                px, py = int(cx + ex), int(ey + R * 0.02)
                for ring in (3, 2, 1):
                    gr = r * (1 + ring * 0.7)
                    gcol = (int(255 * glow / (ring + 1)), int(60 * glow / (ring + 1)), int(30 * glow / (ring + 1)))
                    if gcol != (0, 0, 0):
                        pygame.draw.circle(surface, gcol, (px, py), int(gr))
                pygame.draw.circle(surface, (255, int(200 * glow), int(120 * glow)), (px, py), r)

        # Nose cavity (inverted heart/triangle).
        nose = [
            (cx, cy + R * 0.20),
            (cx - R * 0.16, cy + R * 0.52),
            (cx - R * 0.05, cy + R * 0.48),
            (cx, cy + R * 0.58),
            (cx + R * 0.05, cy + R * 0.48),
            (cx + R * 0.16, cy + R * 0.52),
        ]
        pygame.draw.polygon(surface, cavity, [(int(x), int(y)) for x, y in nose])

        # Cheek hollows.
        self._ellipse(surface, bone_shadow, cx - R * 0.58, cy + R * 0.62, R * 0.15, R * 0.22)
        self._ellipse(surface, bone_shadow, cx + R * 0.58, cy + R * 0.62, R * 0.15, R * 0.22)

        # Upper teeth row.
        teeth_y = cy + R * 0.72
        tooth_w = R * 0.16
        tooth_h = R * 0.24
        for i in range(-2, 3):
            tx = cx + i * tooth_w * 1.02
            rect = pygame.Rect(int(tx - tooth_w * 0.45), int(teeth_y), max(2, int(tooth_w * 0.9)), max(2, int(tooth_h)))
            pygame.draw.rect(surface, bone, rect)
            pygame.draw.rect(surface, bone_dark, rect, max(1, int(round(self.scale))))
        # Dark mouth gap between upper and lower teeth.
        pygame.draw.line(
            surface,
            cavity,
            (int(cx - R * 0.36), int(teeth_y + tooth_h * 1.05)),
            (int(cx + R * 0.36), int(teeth_y + tooth_h * 1.05)),
            max(2, int(R * 0.05)),
        )
        # Lower teeth row.
        lower_y = teeth_y + tooth_h * 1.12
        for i in range(-2, 3):
            tx = cx + i * tooth_w * 1.02
            rect = pygame.Rect(int(tx - tooth_w * 0.42), int(lower_y), max(2, int(tooth_w * 0.84)), max(2, int(tooth_h * 0.75)))
            pygame.draw.rect(surface, bone_shadow, rect)
            pygame.draw.rect(surface, bone_dark, rect, max(1, int(round(self.scale))))

        # Cracks on forehead.
        crack = [
            (cx + R * 0.12, cy - R * 0.92),
            (cx + R * 0.04, cy - R * 0.74),
            (cx + R * 0.14, cy - R * 0.62),
            (cx + R * 0.06, cy - R * 0.48),
        ]
        pygame.draw.lines(surface, bone_dark, False, [(int(x), int(y)) for x, y in crack], max(1, int(round(1.5 * self.scale))))

    def _draw_greeting(self, surface: pygame.Surface) -> None:
        font = self._font
        if font is None:
            return
        pulse = 0.5 + 0.5 * math.sin(self.time * 0.07)
        text = "Happy Halloween"
        # Slight flicker occasionally.
        flicker = 0.92 + 0.08 * math.sin(self.time * 0.31)
        if random.random() < 0.01:
            flicker *= 0.65
        main_color = (int(255 * flicker), int((150 + 50 * pulse) * flicker), int(40 * flicker))
        glow_color = (int((150 + 60 * pulse) * flicker), 30, 10)
        shadow_color = (40, 5, 10)
        main = font.render(text, True, main_color)
        glow = font.render(text, True, glow_color)
        shadow = font.render(text, True, shadow_color)
        max_w = self.width * 0.88
        if main.get_width() > max_w:
            scale = max_w / main.get_width()
            size = (int(main.get_width() * scale), int(main.get_height() * scale))
            main = pygame.transform.smoothscale(main, size)
            glow = pygame.transform.smoothscale(glow, size)
            shadow = pygame.transform.smoothscale(shadow, size)
        x = (self.width - main.get_width()) // 2
        y = int(self.height * 0.83) - main.get_height() // 2
        for dx, dy in ((-5, 4), (5, 4), (0, 6), (0, 3)):
            surface.blit(glow, (x + dx, y + dy))
        surface.blit(shadow, (x + 2, y + 2))
        surface.blit(main, (x, y))

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))

        # Rising embers.
        for e in self.embers:
            r, g, b = e["color"]
            fade = 0.5 + 0.5 * math.sin(e["phase"])
            color = (int(r * fade), int(g * fade), int(b * fade))
            pygame.draw.circle(surface, color, (int(e["x"]), int(e["y"])), e["size"])

        self._draw_skull(surface)
        self._draw_greeting(surface)

        # Drifting mist in front.
        self.fog_layer.fill((0, 0, 0, 0))
        for band in self.fog_bands:
            rect = pygame.Rect(int(band["x"]), int(band["y"]), int(band["w"]), int(band["h"]))
            pygame.draw.ellipse(self.fog_layer, (110, 150, 130, band["alpha"]), rect)
        surface.blit(self.fog_layer, (0, 0))
