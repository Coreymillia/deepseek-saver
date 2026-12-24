#!/usr/bin/env python3
"""Firework Puddles screensaver.

A slow, liquid take on fireworks. Rising glowing seeds bloom into soft
paint-like splats instead of sharp starbursts; thick viscous droplets
drip from the splats and land in a dark reflecting water plane, where
they merge into glowing puddles and ripple outward before fading.
"""

from __future__ import annotations

import math
import random

import pygame

from .fireworks_common import (
    LIQUID_PALETTE,
    GlowCache,
    draw_stars,
    make_gradient,
    make_stars,
)


class FireworksPuddles:
    """Slow liquid fireworks that splash and pool into glowing puddles."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)
        self.water_y = int(height * 0.72)

        self.glow = GlowCache()
        self.bg = self._build_background()
        self.stars = make_stars(
            width,
            height,
            max(22, int(width * height / 18000)),
            height * 0.62,
            scale=self.scale,
        )

        self.layer = pygame.Surface((width, height))
        self.layer.fill((0, 0, 0))
        self.fade_surface = pygame.Surface((width, height), pygame.SRCALPHA)
        self.fade_surface.fill((0, 0, 0, 19))

        self.rockets: list[dict] = []
        self.particles: list[dict] = []
        self.blobs: list[dict] = []
        self.puddles: list[dict] = []
        self.ripples: list[dict] = []
        self.frame = 0
        self.launch_timer = 12

    def _build_background(self) -> pygame.Surface:
        w, h = self.width, self.height
        scale = self.scale
        water_y = self.water_y
        bg = make_gradient(w, h, (5, 7, 26), (40, 22, 56), bands=36)

        # Distant shoreline hills along the waterline.
        points = [(0, water_y)]
        for i in range(41):
            x = w * i / 40.0
            y = water_y - (h * 0.028) * (
                0.5 + 0.5 * math.sin(i * 0.33 + 1.7)
            ) - random.uniform(0, h * 0.012)
            points.append((x, y))
        points += [(w, water_y), (w, h), (0, h)]
        pygame.draw.polygon(bg, (10, 11, 28), points)

        # Dark glossy water plane.
        bands = 22
        top = (20, 22, 50)
        bottom = (3, 4, 15)
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            y0 = water_y + band * (h - water_y) // bands
            y1 = water_y + (band + 1) * (h - water_y) // bands
            pygame.draw.rect(bg, color, pygame.Rect(0, y0, w, y1 - y0))

        # Soft static shimmer streaks on the water.
        for _ in range(70):
            y = random.uniform(water_y + 4 * scale, h - 4 * scale)
            depth = (y - water_y) / max(1.0, h - water_y)
            x = random.uniform(0, w)
            length = random.uniform(8, 34) * scale * (0.5 + depth)
            c = random.choice(((26, 30, 62), (18, 22, 50), (32, 36, 72)))
            pygame.draw.line(bg, c, (int(x), int(y)), (int(x + length), int(y)), 1)

        # Faint horizon glow strip.
        pygame.draw.line(
            bg, (54, 40, 88), (0, water_y), (w, water_y), max(1, int(1.5 * scale))
        )
        return bg

    def _make_droplet(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        radius: float,
        color,
        life: int,
        land_y: float,
        drag: float,
        gravity: float,
        splash: bool = False,
        shimmer: bool = False,
    ) -> dict:
        return {
            "x": x,
            "y": y,
            "vx": vx,
            "vy": vy,
            "radius": radius,
            "color": color,
            "life": life,
            "max_life": life,
            "land_y": land_y,
            "drag": drag,
            "gravity": gravity,
            "splash": splash,
            "shimmer": shimmer,
            "phase": random.randint(0, 7),
        }

    def _launch(self) -> None:
        scale = self.scale
        gravity = 0.05 * scale
        start_y = self.water_y - 2 * scale
        target_y = random.uniform(self.height * 0.16, self.height * 0.44)
        rise = max(20.0, start_y - target_y)
        vy = -math.sqrt(2.0 * gravity * rise)
        self.rockets.append(
            {
                "x": random.uniform(self.width * 0.14, self.width * 0.86),
                "y": start_y,
                "vx": random.uniform(-0.28, 0.28) * scale,
                "vy": vy,
                "gravity": gravity,
                "target_y": target_y,
                "color": random.choice(LIQUID_PALETTE),
                "phase": 0,
            }
        )

    def _burst(self, x: float, y: float, color) -> None:
        scale = self.scale
        size = random.uniform(0.72, 1.38)
        alt = random.choice([c for c in LIQUID_PALETTE if c != color])
        light = tuple(min(255, int(c * 0.55 + 130)) for c in color)
        target_r = random.uniform(30.0, 56.0) * scale * size

        lobe_count = random.randint(5, 7)
        start = random.uniform(0, math.tau)
        lobes = []
        for i in range(lobe_count):
            lobes.append(
                (
                    start + i * math.tau / lobe_count + random.uniform(-0.28, 0.28),
                    random.uniform(0.55, 0.92),
                    random.uniform(0.34, 0.55),
                )
            )
        life = random.randint(38, 54)
        self.blobs.append(
            {
                "x": x,
                "y": y,
                "target": target_r,
                "color": color,
                "light": light,
                "age": 0,
                "life": life,
                "max_life": life,
                "lobes": lobes,
                "drips_left": random.randint(8, 18),
            }
        )
        if len(self.blobs) > 6:
            self.blobs.pop(0)

        # Viscous spray droplets radiating from the splat.
        count = random.randint(16, 30)
        for i in range(count):
            angle = random.uniform(0, math.tau)
            v = random.uniform(1.0, 3.0) * scale * size
            if i % 7 == 0:
                c = light
            elif i % 5 == 0:
                c = alt
            else:
                c = color
            land_y = random.uniform(
                self.water_y + 0.04 * self.height,
                self.height - 0.06 * self.height,
            )
            self.particles.append(
                self._make_droplet(
                    x + math.cos(angle) * 4 * scale,
                    y + math.sin(angle) * 4 * scale,
                    math.cos(angle) * v,
                    math.sin(angle) * v * 0.9 - 0.3 * scale,
                    random.uniform(2.0, 3.8) * scale,
                    c,
                    life=random.randint(120, 180),
                    land_y=land_y,
                    drag=0.985,
                    gravity=0.046 * scale,
                )
            )

    def _add_ripple(self, x: float, y: float, start_r: float, color) -> None:
        self.ripples.append(
            {
                "x": x,
                "y": y,
                "r": start_r * 0.8,
                "r_max": start_r * random.uniform(2.6, 3.4),
                "life": 44,
                "max_life": 44,
                "color": color,
            }
        )
        if len(self.ripples) > 28:
            self.ripples.pop(0)

    def _land(self, d: dict) -> None:
        color = d["color"]
        drop_r = d["radius"]
        land_y = d["land_y"]
        scale = self.scale

        target = None
        best = 1e9
        for p in self.puddles:
            dist = math.hypot(p["x"] - d["x"], (p["y"] - land_y) * 2.2)
            limit = max(p["r"], 8 * scale) * 2.2 + drop_r * 2.0
            if dist < limit and dist < best:
                best = dist
                target = p

        if target is not None:
            target["r_target"] = min(
                target["r_target"] + drop_r * 1.15, 60.0 * scale
            )
            target["life"] = min(
                target["max_life"], max(target["life"], target["max_life"] * 0.75)
            )
            tc = target["color"]
            target["color"] = tuple(
                int(tc[i] * 0.8 + color[i] * 0.2) for i in range(3)
            )
            self._add_ripple(
                target["x"], target["y"], max(target["r"] * 1.1, 8 * scale), target["color"]
            )
            px, py, pr = target["x"], target["y"], target["r"]
        else:
            pr = max(5.0 * scale, drop_r * 1.3)
            max_life = random.randint(240, 380)
            puddle = {
                "x": d["x"],
                "y": land_y,
                "r": pr * 0.5,
                "r_target": pr * random.uniform(1.6, 2.5),
                "color": color,
                "life": max_life,
                "max_life": max_life,
            }
            self.puddles.append(puddle)
            self._add_ripple(d["x"], land_y, pr, color)
            if len(self.puddles) > 36:
                self.puddles.pop(0)
            px, py, pr = puddle["x"], puddle["y"], puddle["r"]

        if d["splash"]:
            return

        # Little splash droplets that fall straight back into the puddle.
        for _ in range(random.randint(3, 6)):
            angle = random.uniform(math.pi * 1.1, math.pi * 1.9)
            v = random.uniform(0.8, 2.0) * scale
            r = random.uniform(1.6, 2.8) * scale
            self.particles.append(
                self._make_droplet(
                    px + random.uniform(-pr, pr),
                    py - 2 * scale,
                    math.cos(angle) * v,
                    math.sin(angle) * v,
                    r,
                    color,
                    life=random.randint(30, 60),
                    land_y=land_y,
                    drag=0.99,
                    gravity=0.05 * scale,
                    splash=True,
                )
            )

    def update(self) -> None:
        self.frame += 1
        scale = self.scale

        self.launch_timer -= 1
        if self.launch_timer <= 0:
            if len(self.rockets) < 2:
                self._launch()
            self.launch_timer = random.randint(55, 105)

        new_particles: list[dict] = []
        for rocket in self.rockets[:]:
            rocket["x"] += rocket["vx"]
            rocket["y"] += rocket["vy"]
            rocket["vy"] += rocket["gravity"]
            rocket["phase"] += 1
            if rocket["phase"] % 3 == 0:
                c = rocket["color"]
                light = tuple(min(255, int(v * 0.6 + 110)) for v in c)
                new_particles.append(
                    self._make_droplet(
                        rocket["x"] + random.uniform(-1.5, 1.5) * scale,
                        rocket["y"] + random.uniform(0, 3) * scale,
                        random.uniform(-0.3, 0.3) * scale,
                        random.uniform(0.2, 0.8) * scale,
                        random.uniform(1.2, 2.2) * scale,
                        light,
                        life=random.randint(16, 32),
                        land_y=self.height + 100,
                        drag=0.96,
                        gravity=0.01 * scale,
                        shimmer=True,
                    )
                )
            if rocket["vy"] >= -0.25 * scale or rocket["y"] <= rocket["target_y"]:
                self._burst(rocket["x"], rocket["y"], rocket["color"])
                self.rockets.remove(rocket)
        if new_particles:
            self.particles.extend(new_particles)

        # Expanding paint-like splats and their slow drips.
        spawned: list[dict] = []
        for blob in self.blobs[:]:
            blob["age"] += 1
            blob["life"] -= 1
            if blob["drips_left"] > 0 and blob["age"] % 2 == 0:
                lobe = random.choice(blob["lobes"])
                grow = min(1.0, blob["age"] / 10.0)
                ease = 1.0 - (1.0 - grow) ** 2
                rad = blob["target"] * ease
                lx = blob["x"] + math.cos(lobe[0]) * lobe[1] * rad
                ly = blob["y"] + math.sin(lobe[0]) * lobe[1] * rad * 0.85
                spawned.append(
                    self._make_droplet(
                        lx + random.uniform(-2, 2) * scale,
                        ly + random.uniform(-2, 2) * scale,
                        random.uniform(-0.5, 0.5) * scale,
                        random.uniform(0.2, 1.2) * scale,
                        random.uniform(2.2, 4.0) * scale,
                        blob["color"],
                        life=random.randint(130, 190),
                        land_y=random.uniform(
                            self.water_y + 0.05 * self.height,
                            self.height - 0.05 * self.height,
                        ),
                        drag=0.992,
                        gravity=0.042 * scale,
                    )
                )
                blob["drips_left"] -= 1
            if blob["life"] <= 0:
                self.blobs.remove(blob)
        if spawned:
            self.particles.extend(spawned)

        # Falling droplets.
        alive: list[dict] = []
        for d in self.particles:
            d["x"] += d["vx"]
            d["y"] += d["vy"]
            d["vx"] *= d["drag"]
            d["vy"] = d["vy"] * d["drag"] + d["gravity"]
            d["life"] -= 1
            if d["y"] >= d["land_y"] and not d["shimmer"]:
                self._land(d)
                continue
            if (
                d["life"] > 0
                and d["y"] < self.height + 30
                and -30 < d["x"] < self.width + 30
            ):
                alive.append(d)
        self.particles = alive
        if len(self.particles) > 260:
            self.particles = self.particles[-260:]

        # Puddles grow and slowly evaporate.
        for p in self.puddles:
            p["r"] += (p["r_target"] - p["r"]) * 0.06
            p["life"] -= 1
        self.puddles = [p for p in self.puddles if p["life"] > 0]

        # Ripple rings expand and fade.
        for rip in self.ripples:
            rip["r"] += (rip["r_max"] - rip["r"]) * 0.075
            rip["life"] -= 1
        self.ripples = [rip for rip in self.ripples if rip["life"] > 0]

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))
        draw_stars(surface, self.stars, self.frame)

        glow = self.glow
        frame = self.frame

        # Ripple rings on the water.
        for rip in self.ripples:
            fade = (rip["life"] / rip["max_life"]) ** 1.2
            rx = rip["r"]
            glow.draw_ring(
                surface,
                rip["color"],
                rx,
                rx * 0.38,
                rip["x"],
                rip["y"],
                brightness=0.8 * fade,
                thickness=max(1, int(round(1.5 * self.scale))),
            )

        # Glowing puddles with shimmering widths.
        for p in self.puddles:
            fade = min(1.0, p["life"] / 60.0)
            if fade <= 0.0:
                continue
            wobble = 1.0 + 0.03 * math.sin(frame * 0.05 + p["x"] * 0.013)
            rx = p["r"] * 1.55 * wobble
            ry = p["r"] * 0.42
            glow.draw_flat(
                surface, p["color"], rx, ry, p["x"], p["y"], brightness=0.65 * fade
            )
            glow.draw_flat(
                surface,
                p["color"],
                rx * 0.62,
                ry * 0.62,
                p["x"],
                p["y"],
                brightness=0.55 * fade,
            )
            glow.draw_flat(
                surface,
                (255, 255, 255),
                rx * 0.26,
                ry * 0.2,
                p["x"],
                p["y"],
                brightness=0.18 * fade,
            )

        # Droplets and their viscous trails on a slow-fading layer.
        layer = self.layer
        layer.blit(self.fade_surface, (0, 0))
        for d in self.particles:
            fade = min(1.0, d["life"] / 25.0)
            brightness = 0.9 * fade
            radius = d["radius"] * (0.75 + 0.25 * fade)
            glow.draw(
                layer, d["color"], radius, d["x"], d["y"], brightness=brightness
            )
        for rocket in self.rockets:
            glow.draw(
                layer, (255, 250, 235), 4.5 * self.scale,
                rocket["x"], rocket["y"], brightness=0.95,
            )
            glow.draw(
                layer, rocket["color"], 3.4 * self.scale,
                rocket["x"], rocket["y"], brightness=0.75,
            )
        surface.blit(layer, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

        # Liquid splats.
        for b in self.blobs:
            progress = b["age"] / b["max_life"]
            grow = 1.0 - (1.0 - min(1.0, b["age"] / 9.0)) ** 2
            fade = (
                1.0
                if progress < 0.45
                else max(0.0, 1.0 - (progress - 0.45) / 0.55)
            )
            if fade <= 0.0:
                continue
            radius = b["target"] * grow * (0.92 + 0.08 * (1.0 - progress))
            glow.draw_flat(
                surface,
                b["color"],
                radius * 1.25,
                radius * 0.85,
                b["x"],
                b["y"],
                brightness=0.72 * fade,
            )
            for angle, dist, rfac in b["lobes"]:
                lx = b["x"] + math.cos(angle) * dist * radius
                ly = b["y"] + math.sin(angle) * dist * radius * 0.82
                lr = radius * rfac
                glow.draw_flat(
                    surface,
                    b["color"],
                    lr * 1.15,
                    lr * 0.9,
                    lx,
                    ly,
                    brightness=0.62 * fade,
                )
            glow.draw_flat(
                surface,
                b["light"],
                radius * 0.45,
                radius * 0.33,
                b["x"],
                b["y"],
                brightness=0.35 * fade,
            )
