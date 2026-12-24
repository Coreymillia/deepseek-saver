#!/usr/bin/env python3
"""Ribbon Wave screensaver variations.

Flowing sine-wave ribbons drawn as filled, gradient-shaded bands that drift
across the screen. Three presets are provided:

  * ``ribbon_wave_fine``    - many thin, cool-toned ribbons (cyan/blue/violet)
  * ``ribbon_wave_bold``    - a few wide, warm ribbons (red/orange/gold)
  * ``ribbon_wave_rainbow`` - medium ribbons cycling through the full spectrum

Each ribbon is polygonalized along its centerline and filled as a stack of
narrow horizontal strips so the band gets a soft rounded highlight instead of
a flat fill. Everything is resolution-independent; the geometry is derived
from the screen size on construction.
"""

from __future__ import annotations

import colorsys
import math
import random

import pygame

TAU = math.tau


def _hsv_color(hue: float, sat: float, val: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb(hue % 1.0, max(0.0, min(1.0, sat)), max(0.0, min(1.0, val)))
    return (int(r * 255.0), int(g * 255.0), int(b * 255.0))


# --- presets -----------------------------------------------------------------

_FINE = {
    "bg": (2, 5, 14),
    "count": 15,
    "spread": 0.92,        # fraction of screen height the centers occupy
    "amp": (0.030, 0.100), # primary amplitude as a fraction of screen height
    "amp2": (0.008, 0.030),
    "thickness": 0.040,    # ribbon width as a fraction of min(width, height)
    "thickness_jitter": (0.7, 1.3),
    "strips": 4,
    "speed": (0.35, 0.85),
    "drift": 0.030,
    "hue": (0.50, 0.80),   # cyan -> blue -> violet
    "hue_span": 0.20,
    "hue_speed": 0.012,
    "sat": 0.80,
    "val": 0.98,
    "seed": 7331,
}

_BOLD = {
    "bg": (7, 3, 2),
    "count": 5,
    "spread": 0.86,
    "amp": (0.090, 0.260),
    "amp2": (0.020, 0.070),
    "thickness": 0.155,
    "thickness_jitter": (0.75, 1.25),
    "strips": 5,
    "speed": (0.22, 0.50),
    "drift": 0.045,
    "hue": (0.98, 1.14),   # red -> orange -> gold
    "hue_span": 0.16,
    "hue_speed": 0.008,
    "sat": 0.86,
    "val": 1.0,
    "seed": 2024,
}

_RAINBOW = {
    "bg": (3, 3, 9),
    "count": 9,
    "spread": 0.90,
    "amp": (0.050, 0.180),
    "amp2": (0.015, 0.050),
    "thickness": 0.085,
    "thickness_jitter": (0.8, 1.2),
    "strips": 4,
    "speed": (0.28, 0.62),
    "drift": 0.040,
    "hue": (0.0, 1.0),
    "hue_span": 1.0,
    "hue_speed": 0.035,
    "sat": 0.82,
    "val": 0.99,
    "seed": 4242,
}


class _RibbonWaveBase:
    """Shared ribbon renderer; subclasses supply a ``PRESET`` dict."""

    PRESET: dict = _FINE

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        preset = dict(self.PRESET)
        self.preset = preset
        self.bg = preset["bg"]
        self.time = 0.0

        # ~90 samples across the width keeps the curves smooth while
        # limiting the polygon vertex count (fill cost scales with vertices).
        step = max(10, width // 90)
        self.xs = list(range(0, width + step, step))
        self.ribbons = [
            self._make_ribbon(i, preset) for i in range(preset["count"])
        ]

    def _make_ribbon(self, index: int, preset: dict) -> dict:
        rng = random.Random(preset["seed"] + index * 7919)
        count = max(1, preset["count"])
        spread = preset["spread"]
        frac = ((index + 0.5) / count) - 0.5
        base = 0.5 + frac * spread
        amp_lo, amp_hi = preset["amp"]
        amp2_lo, amp2_hi = preset["amp2"]
        speed_lo, speed_hi = preset["speed"]
        thick_lo, thick_hi = preset["thickness_jitter"]
        hue_lo, hue_hi = preset["hue"]

        thickness = (
            preset["thickness"] * self.unit * rng.uniform(thick_lo, thick_hi)
        )
        # Enough strips for visible shading, but never thinner than a pixel.
        strips = max(2, min(preset["strips"], int(thickness)))
        return {
            "base": base,
            "amp": self.height * rng.uniform(amp_lo, amp_hi),
            "amp2": self.height * rng.uniform(amp2_lo, amp2_hi),
            "freq": rng.uniform(0.55, 1.55),        # cycles across the width
            "freq2": rng.uniform(1.6, 3.1),
            "phase": rng.uniform(0.0, TAU),
            "phase2": rng.uniform(0.0, TAU),
            "speed": rng.uniform(speed_lo, speed_hi) * rng.choice((-1.0, 1.0)),
            "speed2": rng.uniform(0.15, 0.45) * rng.choice((-1.0, 1.0)),
            "drift": preset["drift"],
            "drift_speed": rng.uniform(0.12, 0.35),
            "thickness": thickness,
            "strips": strips,
            "hue": rng.uniform(hue_lo, hue_hi),
            "hue_speed": preset["hue_speed"] * rng.choice((-1.0, 1.0)),
        }

    def _centerline(self, ribbon: dict, t: float) -> list[float]:
        """Vertical center of the ribbon at each sample x."""
        inv_w = 1.0 / max(1, self.width)
        k1 = TAU * ribbon["freq"] * inv_w
        k2 = TAU * ribbon["freq2"] * inv_w
        phase = ribbon["phase"] + t * ribbon["speed"]
        phase2 = ribbon["phase2"] + t * ribbon["speed2"]
        base = ribbon["base"] * self.height + (
            ribbon["drift"] * self.height * math.sin(t * ribbon["drift_speed"] + ribbon["phase"])
        )
        amp = ribbon["amp"]
        amp2 = ribbon["amp2"]
        sin = math.sin
        return [
            base + amp * sin(k1 * x + phase) + amp2 * sin(k2 * x + phase2)
            for x in self.xs
        ]

    def update(self) -> None:
        self.time = (self.time + 1.0 / 30.0) % 3600.0

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(self.bg)
        t = self.time
        sat = self.preset["sat"]
        val = self.preset["val"]
        xs = self.xs

        for ribbon in self.ribbons:
            ys = self._centerline(ribbon, t)
            thickness = ribbon["thickness"]
            strips = ribbon["strips"]
            hue = ribbon["hue"] + t * ribbon["hue_speed"]

            for strip in range(strips):
                frac0 = strip / strips - 0.5
                frac1 = (strip + 1) / strips - 0.5
                top = [(x, ys[i] + frac0 * thickness) for i, x in enumerate(xs)]
                bottom = [
                    (x, ys[i] + frac1 * thickness) for i, x in enumerate(xs)
                ]
                # Rounded highlight: brightest in the middle of the band.
                shade = (strip + 0.5) / strips
                band_val = val * (0.42 + 0.58 * math.sin(math.pi * shade))
                color = _hsv_color(hue, sat, band_val)
                pygame.draw.polygon(surface, color, top + bottom[::-1])


class RibbonWaveFine(_RibbonWaveBase):
    """A dense bundle of thin, cool-toned sine ribbons."""

    PRESET = _FINE


class RibbonWaveBold(_RibbonWaveBase):
    """A few wide, warm-toned ribbons with a strong amplitude."""

    PRESET = _BOLD


class RibbonWaveRainbow(_RibbonWaveBase):
    """Medium ribbons cycling slowly through the full spectrum."""

    PRESET = _RAINBOW
