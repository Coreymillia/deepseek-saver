#!/usr/bin/env python3
"""Fireworks Finale screensaver.

A high-energy barrage: faster launches, salvos of shells, oversized
multi-color bursts, crossettes that split mid-air, crackling willows,
and strobing glitter.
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

SPARK_COLORS = [(255, 255, 255), (255, 240, 190), (255, 210, 120)]


class FireworksFinale:
    """Fast, oversized multi-color fireworks finale."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)
        self.ground_y = int(height * 0.91)

        self.glow = GlowCache()
        self.bg = self._build_background()
        self.skyline = self._build_skyline()
        self.fade_surface = pygame.Surface((width, height), pygame.SRCALPHA)
        self.fade_surface.fill((0, 0, 0, 73))
        self.stars = make_stars(
            width,
            height,
            max(40, int(width * height / 14000)),
            height * 0.66,
            scale=self.scale,
        )

        self.layer = pygame.Surface((width, height))
        self.layer.fill((0, 0, 0))

        self.rockets: list[dict] = []
        self.particles: list[dict] = []
        self.flashes: list[dict] = []
        self.frame = 0
        self.launch_timer = 2

    def _build_background(self) -> pygame.Surface:
        return make_gradient(
            self.width, self.height, (4, 7, 28), (42, 20, 58), bands=36
        )

    def _build_skyline(self) -> pygame.Surface:
        skyline = pygame.Surface((self.width, self.height))
        skyline.fill((0, 0, 0))
        skyline.set_colorkey((0, 0, 0))
        horizon = self.ground_y
        pygame.draw.rect(
            skyline,
            (2, 3, 12),
            pygame.Rect(0, horizon, self.width, self.height - horizon),
        )

        scale = self.scale
        x = -int(8 * scale)
        while x < self.width:
            bw = random.randint(int(22 * scale), int(58 * scale))
            bh = random.randint(int(self.height * 0.04), int(self.height * 0.19))
            color = random.choice(((6, 7, 20), (8, 8, 24), (10, 10, 28)))
            top = horizon - bh
            pygame.draw.rect(skyline, color, pygame.Rect(x, top, bw, bh))
            if random.random() < 0.30:
                ax = x + bw // 2
                ah = random.randint(int(8 * scale), int(22 * scale))
                pygame.draw.line(
                    skyline, color, (ax, top), (ax, top - ah), max(1, int(1.5 * scale))
                )
                if random.random() < 0.5:
                    pygame.draw.circle(
                        skyline, (120, 40, 40), (ax, top - ah), max(1, int(1.8 * scale))
                    )
            step = max(4, int(6 * scale))
            win_w = max(1, int(2 * scale))
            win_h = max(1, int(3 * scale))
            for wy in range(top + step, horizon - step, step * 2):
                for wx in range(x + step, x + bw - step, step * 2):
                    if random.random() < 0.38:
                        wc = random.choice(
                            (
                                (84, 64, 32),
                                (58, 46, 30),
                                (104, 78, 40),
                                (34, 52, 70),
                                (110, 96, 70),
                            )
                        )
                        pygame.draw.rect(
                            skyline, wc, pygame.Rect(wx, wy, win_w, win_h)
                        )
            x += bw + random.randint(0, int(3 * scale))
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
        strobe: bool = False,
        split: dict | None = None,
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
            "strobe": strobe,
            "split": split,
            "phase": random.randint(0, 7),
        }

    def _launch(self, delay: int = 0, x: float | None = None, speed_factor: float = 1.0) -> None:
        scale = self.scale
        color = random.choice(FIREWORK_PALETTE)
        if x is None:
            x = random.uniform(self.width * 0.08, self.width * 0.92)
        self.rockets.append(
            {
                "x": x,
                "y": self.ground_y,
                "vx": random.uniform(-0.7, 0.7) * scale,
                "vy": -random.uniform(7.8, 10.8) * scale * speed_factor,
                "target_y": random.uniform(self.height * 0.10, self.height * 0.46),
                "color": color,
                "phase": 0,
                "delay": delay,
            }
        )

    def _burst(self, x: float, y: float, base_color) -> None:
        scale = self.scale
        kind = random.choices(
            ("peony", "chrysanthemum", "double_ring", "crossette", "crackle", "strobe"),
            weights=(26, 20, 16, 17, 12, 9),
        )[0]
        size = random.uniform(0.85, 1.55)
        base = base_color
        alt = random.choice([c for c in FIREWORK_PALETTE if c != base])
        s = scale * size

        self.flashes.append(
            {
                "x": x,
                "y": y,
                "radius": 66.0 * scale * size,
                "life": 14,
                "max_life": 14,
                "color": base,
            }
        )
        add = self.particles.append

        if kind == "peony":
            count = random.randint(88, 136)
            speed = random.uniform(4.2, 6.0)
            two_tone = random.random() < 0.55
            for i in range(count):
                angle = random.uniform(0, math.tau)
                # Ring-like shell with a little inner fill for density.
                if i % 4 == 0:
                    v = speed * s * random.uniform(0.35, 0.7)
                else:
                    v = speed * s * random.uniform(0.85, 1.06)
                color = alt if (two_tone and i % 3 == 0) else base
                add(
                    self._spark(
                        x,
                        y,
                        math.cos(angle) * v,
                        math.sin(angle) * v,
                        random.randint(42, 62),
                        random.uniform(2.2, 3.2) * scale,
                        color,
                        drag=0.962,
                        gravity=0.075 * scale,
                        glitter=(i % 4 == 0),
                        twinkle=(i % 7 == 0),
                    )
                )
        elif kind == "chrysanthemum":
            count = random.randint(72, 116)
            speed = random.uniform(3.6, 5.0)
            two_tone = random.random() < 0.5
            for i in range(count):
                angle = random.uniform(0, math.tau)
                v = speed * s * random.uniform(0.82, 1.05)
                color = alt if (two_tone and i % 4 == 0) else base
                add(
                    self._spark(
                        x,
                        y,
                        math.cos(angle) * v,
                        math.sin(angle) * v,
                        random.randint(62, 88),
                        random.uniform(2.0, 2.8) * scale,
                        color,
                        drag=0.972,
                        gravity=0.08 * scale,
                        glitter=True,
                    )
                )
        elif kind == "double_ring":
            for ring_index, (ring_color, speed, squash, tilt, phase) in enumerate(
                (
                    (base, random.uniform(4.4, 5.6), random.uniform(0.3, 0.75), random.uniform(0, math.pi), 0.0),
                    (alt, random.uniform(3.0, 3.8), random.uniform(0.55, 0.95), random.uniform(0, math.pi), math.tau / 6),
                )
            ):
                count = random.randint(34, 42)
                ct, st = math.cos(tilt), math.sin(tilt)
                for i in range(count):
                    a = i / count * math.tau + phase + random.uniform(-0.03, 0.03)
                    dx = math.cos(a)
                    dy = math.sin(a) * squash
                    rx = dx * ct - dy * st
                    ry = dx * st + dy * ct
                    v = speed * s * random.uniform(0.95, 1.04)
                    add(
                        self._spark(
                            x,
                            y,
                            rx * v,
                            ry * v,
                            random.randint(46, 64),
                            random.uniform(2.1, 2.9) * scale,
                            ring_color,
                            drag=0.97,
                            gravity=0.05 * scale,
                            twinkle=(ring_index == 1 and i % 4 == 0),
                        )
                    )
        elif kind == "crossette":
            count = random.randint(14, 20)
            start = random.uniform(0, math.tau)
            for i in range(count):
                angle = start + i / count * math.tau + random.uniform(-0.12, 0.12)
                v = random.uniform(3.8, 4.8) * s
                split_life = random.randint(22, 30)
                add(
                    self._spark(
                        x,
                        y,
                        math.cos(angle) * v,
                        math.sin(angle) * v,
                        random.randint(52, 68),
                        random.uniform(2.8, 3.8) * scale,
                        base,
                        drag=0.974,
                        gravity=0.065 * scale,
                        split={
                            "life": split_life,
                            "color": alt,
                            "count": 4,
                            "speed": random.uniform(1.3, 1.8) * scale,
                            "phase": angle,
                        },
                    )
                )
        elif kind == "crackle":
            count = random.randint(44, 62)
            speed = random.uniform(2.7, 3.8)
            warm = random.sample(WARM_PALETTE, 3)
            for i in range(count):
                angle = random.uniform(0, math.tau)
                v = speed * s * random.uniform(0.7, 1.05)
                add(
                    self._spark(
                        x,
                        y,
                        math.cos(angle) * v,
                        math.sin(angle) * v,
                        random.randint(82, 112),
                        random.uniform(1.8, 2.6) * scale,
                        warm[i % len(warm)],
                        drag=0.982,
                        gravity=0.10 * scale,
                        glitter=True,
                        twinkle=True,
                        emit=(i % 3 == 0),
                    )
                )
        else:  # strobe
            count = random.randint(60, 84)
            speed = random.uniform(3.6, 5.0)
            for i in range(count):
                angle = random.uniform(0, math.tau)
                v = speed * s * random.uniform(0.8, 1.05)
                color = (255, 255, 255) if i % 3 == 0 else (alt if i % 2 else base)
                add(
                    self._spark(
                        x,
                        y,
                        math.cos(angle) * v,
                        math.sin(angle) * v,
                        random.randint(44, 64),
                        random.uniform(2.2, 3.0) * scale,
                        color,
                        drag=0.964,
                        gravity=0.055 * scale,
                        strobe=True,
                    )
                )

    def _split_particle(self, p: dict, extra: list[dict]) -> None:
        split = p["split"]
        speed = split["speed"]
        start = split["phase"]
        for i in range(split["count"]):
            angle = start + i / split["count"] * math.tau + random.uniform(-0.15, 0.15)
            v = speed * random.uniform(0.85, 1.15)
            extra.append(
                self._spark(
                    p["x"],
                    p["y"],
                    p["vx"] * 0.2 + math.cos(angle) * v,
                    p["vy"] * 0.2 + math.sin(angle) * v,
                    random.randint(26, 40),
                    random.uniform(1.8, 2.4) * self.scale,
                    split["color"] if i % 2 else (255, 255, 255),
                    drag=0.958,
                    gravity=0.065 * self.scale,
                    glitter=(i % 2 == 0),
                )
            )

    def update(self) -> None:
        self.frame += 1
        scale = self.scale

        self.launch_timer -= 1
        if self.launch_timer <= 0:
            active = sum(1 for r in self.rockets if r["delay"] <= 0)
            if active < 7:
                roll = random.random()
                if roll < 0.16:
                    count = 3
                elif roll < 0.45:
                    count = 2
                else:
                    count = 1
                base_x = random.uniform(self.width * 0.12, self.width * 0.88)
                for i in range(count):
                    ox = (i - (count - 1) / 2) * self.width * 0.09
                    self._launch(
                        delay=i * random.randint(2, 5),
                        x=min(self.width * 0.94, max(self.width * 0.06, base_x + ox)),
                        speed_factor=random.uniform(0.88, 1.12),
                    )
            self.launch_timer = random.randint(6, 15)

        extra: list[dict] = []
        for rocket in self.rockets[:]:
            if rocket["delay"] > 0:
                rocket["delay"] -= 1
                continue
            rocket["x"] += rocket["vx"]
            rocket["y"] += rocket["vy"]
            rocket["vy"] += 0.14 * scale
            rocket["phase"] += 1
            if rocket["phase"] % 1 == 0:
                for _ in range(2):
                    extra.append(
                        self._spark(
                            rocket["x"] + random.uniform(-2, 2) * scale,
                            rocket["y"] + random.uniform(0, 4) * scale,
                            random.uniform(-0.5, 0.5) * scale,
                            random.uniform(0.3, 1.3) * scale,
                            random.randint(8, 18),
                            random.uniform(1.6, 2.6) * scale,
                            random.choice(SPARK_COLORS),
                            drag=0.94,
                            gravity=0.02 * scale,
                        )
                    )
            if rocket["vy"] >= -0.8 * scale or rocket["y"] <= rocket["target_y"]:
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
            if p["split"] is not None and p["life"] == p["split"]["life"]:
                self._split_particle(p, extra)
            if p["emit"] and p["life"] > 8 and p["life"] % 2 == 0:
                extra.append(
                    self._spark(
                        p["x"] + random.uniform(-2, 2) * scale,
                        p["y"] + random.uniform(-2, 2) * scale,
                        random.uniform(-0.7, 0.7) * scale,
                        random.uniform(-0.4, 0.8) * scale,
                        random.randint(10, 24),
                        random.uniform(1.2, 2.0) * scale,
                        random.choice(SPARK_COLORS),
                        drag=0.94,
                        gravity=0.035 * scale,
                        glitter=True,
                        strobe=True,
                    )
                )
            if (
                p["life"] > 0
                and -50 < p["x"] < self.width + 50
                and p["y"] < self.height + 50
            ):
                alive.append(p)
        if extra:
            alive.extend(extra)
        self.particles = alive
        if len(self.particles) > 2200:
            self.particles = self.particles[-2200:]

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
            radius = p["radius"] * (0.45 + 0.55 * fade)
            color = p["color"]
            if p["strobe"]:
                if (frame + p["phase"]) % 2 == 0:
                    radius *= 0.45
                    brightness *= 0.45
                else:
                    brightness = min(1.0, brightness + 0.2)
            elif p["glitter"] and p["life"] < 26 and (frame + p["phase"]) % 3 == 0:
                color = (255, 255, 255)
                radius *= 0.85
                brightness = min(1.0, brightness + 0.25)
            elif p["twinkle"] and (frame + p["phase"]) % 6 == 0:
                radius *= 0.5
            glow.draw(layer, color, radius, p["x"], p["y"], brightness=brightness)

        for rocket in self.rockets:
            if rocket["delay"] > 0:
                continue
            glow.draw(
                layer, (255, 248, 220), 5.0 * self.scale,
                rocket["x"], rocket["y"], brightness=1.0,
            )
            glow.draw(
                layer, rocket["color"], 3.8 * self.scale,
                rocket["x"], rocket["y"], brightness=0.7,
            )

        surface.blit(layer, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

        for f in self.flashes:
            t = f["life"] / f["max_life"]
            glow.draw(
                surface,
                f["color"],
                f["radius"] * (1.6 - 0.7 * t),
                f["x"],
                f["y"],
                brightness=0.6 * (t ** 1.5),
            )

        # Skyline sits in front of the fireworks for depth.
        surface.blit(self.skyline, (0, 0))
