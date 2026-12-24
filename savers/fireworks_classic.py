#!/usr/bin/env python3
"""Classic Fireworks screensaver.

Rockets arc up from behind a city skyline and burst into traditional
peonies, chrysanthemums, rings, willows, and palms with varied speeds,
burst sizes, and colors.
"""

from __future__ import annotations

import math
import random

import pygame

from .fireworks_common import (
    FIREWORK_PALETTE,
    WARM_PALETTE,
    GlowCache,
    draw_stars,
    make_gradient,
    make_stars,
)

GOLD_ACCENTS = [(255, 255, 255), (255, 236, 170), (255, 210, 120)]


class FireworksClassic:
    """Traditional firework shells bursting over a night skyline."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)
        self.ground_y = int(height * 0.90)

        self.glow = GlowCache()
        self.bg = self._build_background()
        self.skyline = self._build_skyline()
        self.fade_surface = pygame.Surface((width, height), pygame.SRCALPHA)
        self.fade_surface.fill((0, 0, 0, 57))
        self.stars = make_stars(
            width,
            height,
            max(50, int(width * height / 10000)),
            height * 0.68,
            scale=self.scale,
        )

        self.layer = pygame.Surface((width, height))
        self.layer.fill((0, 0, 0))

        self.rockets: list[dict] = []
        self.particles: list[dict] = []
        self.flashes: list[dict] = []
        self.frame = 0
        self.launch_timer = 8

    def _build_background(self) -> pygame.Surface:
        return make_gradient(
            self.width, self.height, (3, 5, 20), (30, 18, 46), bands=36
        )

    def _build_skyline(self) -> pygame.Surface:
        skyline = pygame.Surface((self.width, self.height))
        skyline.fill((0, 0, 0))
        skyline.set_colorkey((0, 0, 0))
        horizon = self.ground_y
        pygame.draw.rect(
            skyline,
            (2, 3, 10),
            pygame.Rect(0, horizon, self.width, self.height - horizon),
        )

        scale = self.scale
        x = -int(10 * scale)
        while x < self.width:
            bw = random.randint(int(26 * scale), int(64 * scale))
            bh = random.randint(int(self.height * 0.035), int(self.height * 0.15))
            color = random.choice(((5, 6, 16), (6, 7, 19), (8, 8, 22)))
            top = horizon - bh
            pygame.draw.rect(skyline, color, pygame.Rect(x, top, bw, bh))
            if random.random() < 0.25:
                ax = x + bw // 2
                ah = random.randint(int(6 * scale), int(16 * scale))
                pygame.draw.line(
                    skyline, color, (ax, top), (ax, top - ah), max(1, int(1.5 * scale))
                )
            step = max(4, int(7 * scale))
            win_w = max(1, int(2 * scale))
            win_h = max(1, int(3 * scale))
            for wy in range(top + step, horizon - step, step * 2):
                for wx in range(x + step, x + bw - step, step * 2):
                    if random.random() < 0.30:
                        wc = random.choice(
                            ((66, 52, 28), (44, 38, 26), (86, 66, 36), (30, 44, 58))
                        )
                        pygame.draw.rect(
                            skyline, wc, pygame.Rect(wx, wy, win_w, win_h)
                        )
            x += bw + random.randint(0, int(4 * scale))
        return skyline

    def _spark(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        life: int,
        radius: float,
        color,
        drag: float,
        gravity: float,
        glitter: bool = False,
        twinkle: bool = False,
        emit: bool = False,
    ) -> dict:
        return {
            "x": x,
            "y": y,
            "vx": vx,
            "vy": vy,
            "life": life,
            "max_life": life,
            "radius": radius,
            "color": color,
            "drag": drag,
            "gravity": gravity,
            "glitter": glitter,
            "twinkle": twinkle,
            "emit": emit,
            "phase": random.randint(0, 7),
        }

    def _launch(self) -> None:
        scale = self.scale
        color = random.choice(FIREWORK_PALETTE)
        self.rockets.append(
            {
                "x": random.uniform(self.width * 0.10, self.width * 0.90),
                "y": self.ground_y,
                "vx": random.uniform(-0.45, 0.45) * scale,
                "vy": -random.uniform(5.0, 7.5) * scale,
                "target_y": random.uniform(self.height * 0.14, self.height * 0.52),
                "color": color,
                "phase": 0,
            }
        )

    def _burst(self, x: float, y: float, base_color) -> None:
        scale = self.scale
        kind = random.choices(
            ("peony", "chrysanthemum", "ring", "willow", "palm"),
            weights=(28, 22, 16, 16, 18),
        )[0]
        size = random.uniform(0.75, 1.35)
        base = base_color
        alt = random.choice([c for c in FIREWORK_PALETTE if c != base])
        s = scale * size

        self.flashes.append(
            {
                "x": x,
                "y": y,
                "radius": 46.0 * scale * size,
                "life": 12,
                "max_life": 12,
                "color": base,
            }
        )
        add = self.particles.append

        if kind == "peony":
            count = random.randint(48, 76)
            speed = random.uniform(2.6, 3.9)
            two_tone = random.random() < 0.35
            for i in range(count):
                angle = random.uniform(0, math.tau)
                v = speed * s * random.uniform(0.72, 1.05)
                color = alt if (two_tone and i % 4 == 0) else base
                add(
                    self._spark(
                        x,
                        y,
                        math.cos(angle) * v,
                        math.sin(angle) * v,
                        random.randint(52, 76),
                        random.uniform(1.9, 2.9) * scale,
                        color,
                        drag=0.972,
                        gravity=0.055 * scale,
                        twinkle=(i % 5 == 0),
                    )
                )
        elif kind == "chrysanthemum":
            count = random.randint(54, 86)
            speed = random.uniform(2.3, 3.4)
            two_tone = random.random() < 0.45
            for i in range(count):
                angle = random.uniform(0, math.tau)
                v = speed * s * random.uniform(0.80, 1.06)
                color = alt if (two_tone and i % 3 == 0) else base
                add(
                    self._spark(
                        x,
                        y,
                        math.cos(angle) * v,
                        math.sin(angle) * v,
                        random.randint(78, 108),
                        random.uniform(1.7, 2.5) * scale,
                        color,
                        drag=0.978,
                        gravity=0.052 * scale,
                        glitter=True,
                    )
                )
        elif kind == "ring":
            count = random.randint(44, 60)
            speed = random.uniform(3.0, 3.9)
            squash = random.uniform(0.38, 0.82)
            tilt = random.uniform(0, math.pi)
            ct, st = math.cos(tilt), math.sin(tilt)
            for i in range(count):
                a = i / count * math.tau + random.uniform(-0.04, 0.04)
                dx = math.cos(a)
                dy = math.sin(a) * squash
                rx = dx * ct - dy * st
                ry = dx * st + dy * ct
                v = speed * s * random.uniform(0.94, 1.04)
                color = alt if i % 5 == 0 else base
                add(
                    self._spark(
                        x,
                        y,
                        rx * v,
                        ry * v,
                        random.randint(56, 78),
                        random.uniform(2.0, 2.8) * scale,
                        color,
                        drag=0.975,
                        gravity=0.04 * scale,
                    )
                )
        elif kind == "willow":
            count = random.randint(36, 52)
            speed = random.uniform(1.7, 2.7)
            warm = (
                random.sample(WARM_PALETTE, 2)
                if random.random() < 0.7
                else [base, alt]
            )
            for i in range(count):
                angle = random.uniform(0, math.tau)
                v = speed * s * random.uniform(0.65, 1.05)
                color = warm[i % len(warm)]
                add(
                    self._spark(
                        x,
                        y,
                        math.cos(angle) * v,
                        math.sin(angle) * v,
                        random.randint(100, 140),
                        random.uniform(1.6, 2.4) * scale,
                        color,
                        drag=0.966,
                        gravity=0.085 * scale,
                        glitter=(i % 4 == 0),
                        twinkle=True,
                    )
                )
        else:  # palm
            fronds = random.randint(8, 12)
            speed = random.uniform(2.8, 3.8)
            start = random.uniform(0, math.tau)
            for i in range(fronds):
                angle = start + i / fronds * math.tau + random.uniform(-0.12, 0.12)
                v = speed * s * random.uniform(0.82, 1.04)
                add(
                    self._spark(
                        x,
                        y,
                        math.cos(angle) * v,
                        math.sin(angle) * v,
                        random.randint(78, 104),
                        random.uniform(3.0, 4.2) * scale,
                        base if i % 3 else alt,
                        drag=0.984,
                        gravity=0.072 * scale,
                        emit=True,
                    )
                )

    def update(self) -> None:
        self.frame += 1
        scale = self.scale

        self.launch_timer -= 1
        if self.launch_timer <= 0:
            if len(self.rockets) < 3:
                self._launch()
            self.launch_timer = random.randint(16, 40)

        extra: list[dict] = []
        for rocket in self.rockets[:]:
            rocket["x"] += rocket["vx"]
            rocket["y"] += rocket["vy"]
            rocket["vy"] += 0.10 * scale
            rocket["phase"] += 1
            if rocket["phase"] % 2 == 0:
                extra.append(
                    self._spark(
                        rocket["x"] + random.uniform(-1.5, 1.5) * scale,
                        rocket["y"] + random.uniform(0, 3) * scale,
                        random.uniform(-0.35, 0.35) * scale,
                        random.uniform(0.2, 1.0) * scale,
                        random.randint(10, 22),
                        random.uniform(1.4, 2.4) * scale,
                        random.choice(GOLD_ACCENTS),
                        drag=0.95,
                        gravity=0.015 * scale,
                    )
                )
            if rocket["vy"] >= -0.6 * scale or rocket["y"] <= rocket["target_y"]:
                self._burst(rocket["x"], rocket["y"], rocket["color"])
                self.rockets.remove(rocket)
        if extra:
            self.particles.extend(extra)

        extra = []
        alive = []
        for p in self.particles:
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            p["vx"] *= p["drag"]
            p["vy"] = p["vy"] * p["drag"] + p["gravity"]
            p["life"] -= 1
            if p["emit"] and p["life"] > 6 and p["life"] % 3 == 0:
                extra.append(
                    self._spark(
                        p["x"] + random.uniform(-1.5, 1.5) * scale,
                        p["y"] + random.uniform(-1.5, 1.5) * scale,
                        random.uniform(-0.5, 0.5) * scale,
                        random.uniform(-0.2, 0.7) * scale,
                        random.randint(14, 30),
                        random.uniform(1.2, 2.0) * scale,
                        random.choice(GOLD_ACCENTS),
                        drag=0.95,
                        gravity=0.03 * scale,
                        glitter=True,
                    )
                )
            if (
                p["life"] > 0
                and -40 < p["x"] < self.width + 40
                and p["y"] < self.height + 40
            ):
                alive.append(p)
        if extra:
            alive.extend(extra)
        self.particles = alive
        if len(self.particles) > 1400:
            self.particles = self.particles[-1400:]

        for f in self.flashes:
            f["life"] -= 1
        self.flashes = [f for f in self.flashes if f["life"] > 0]

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))
        draw_stars(surface, self.stars, self.frame)

        layer = self.layer
        layer.blit(self.fade_surface, (0, 0))

        glow = self.glow
        frame = self.frame
        for p in self.particles:
            fade = p["life"] / p["max_life"]
            brightness = 0.35 + 0.65 * fade
            radius = p["radius"] * (0.5 + 0.5 * fade)
            color = p["color"]
            if p["glitter"] and p["life"] < 30 and (frame + p["phase"]) % 4 == 0:
                color = (255, 255, 255)
                radius *= 0.8
                brightness = min(1.0, brightness + 0.25)
            elif p["twinkle"] and (frame + p["phase"]) % 7 == 0:
                radius *= 0.55
            glow.draw(layer, color, radius, p["x"], p["y"], brightness=brightness)

        for rocket in self.rockets:
            glow.draw(
                layer, (255, 245, 210), 4.2 * self.scale,
                rocket["x"], rocket["y"], brightness=1.0,
            )
            glow.draw(
                layer, rocket["color"], 3.2 * self.scale,
                rocket["x"], rocket["y"], brightness=0.7,
            )

        surface.blit(layer, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

        for f in self.flashes:
            t = f["life"] / f["max_life"]
            glow.draw(
                surface,
                f["color"],
                f["radius"] * (1.5 - 0.7 * t),
                f["x"],
                f["y"],
                brightness=0.55 * (t ** 1.6),
            )

        # Skyline sits in front of the fireworks for depth.
        surface.blit(self.skyline, (0, 0))
