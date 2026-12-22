"""Registry of available screensaver designs."""

from __future__ import annotations

import importlib

SAVERS = {
    "retro_geometry": {
        "name": "Retro Geometry",
        "description": "Classic 1990s geometric shapes and colors",
        "module": "retro_geometry",
        "class": "RetroGeometry",
    },
    "bouncing_balls": {
        "name": "Bouncing Balls",
        "description": "Classic bouncing balls with neon trails and glow",
        "module": "bouncing_balls",
        "class": "BouncingBalls",
    },
    "kaleidoscope": {
        "name": "Kaleidoscope",
        "description": "Symmetrical mirrored patterns rotating slowly",
        "module": "kaleidoscope",
        "class": "Kaleidoscope",
    },
    "sierpinski": {
        "name": "Sierpinski Triangle",
        "description": "Chaos-game fractal triangle forming in color",
        "module": "sierpinski",
        "class": "SierpinskiTriangle",
    },
    "campfire": {
        "name": "Campfire",
        "description": "Full-screen flickering fire with rising sparks",
        "module": "campfire",
        "class": "Campfire",
    },
    "dragon_curve": {
        "name": "Dragon Curve",
        "description": "Growing neon Heighway dragon curve",
        "module": "dragon_curve",
        "class": "DragonCurve",
    },
    "matrix_rain": {
        "name": "Matrix Rain",
        "description": "Classic green falling glyph streams",
        "module": "matrix_rain",
        "class": "MatrixRain",
    },
    "raindrops": {
        "name": "Raindrops",
        "description": "Realistic rain with splashes and puddles",
        "module": "raindrops",
        "class": "Raindrops",
    },
    "neon_rain": {
        "name": "Neon Rain",
        "description": "Tiny neon green and blue shapes falling densely",
        "module": "neon_rain",
        "class": "NeonRain",
    },
    "plasma_field": {
        "name": "Plasma Field",
        "description": "Retro mathematical plasma colors flowing smoothly",
        "module": "plasma_field",
        "class": "PlasmaField",
    },
    "julia_set": {
        "name": "Julia Set",
        "description": "Morphing animated fractal in psychedelic colors",
        "module": "julia_set",
        "class": "JuliaSet",
    },
}


def get_saver(name: str, width: int, height: int):
    info = SAVERS.get(name) or SAVERS["retro_geometry"]
    module = importlib.import_module(f".{info['module']}", __name__)
    cls = getattr(module, info["class"])
    return cls(width, height)
