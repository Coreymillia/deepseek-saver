"""Registry of available screensaver designs."""

from __future__ import annotations

import importlib
import inspect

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
    "ribbon_wave_fine": {
        "name": "Ribbon Wave (Fine)",
        "description": "Dense bundle of thin cool-toned sine ribbons drifting across the screen",
        "module": "ribbon_wave",
        "class": "RibbonWaveFine",
    },
    "ribbon_wave_bold": {
        "name": "Ribbon Wave (Bold)",
        "description": "A few wide warm-toned ribbons with big amplitude and bold shading",
        "module": "ribbon_wave",
        "class": "RibbonWaveBold",
    },
    "ribbon_wave_rainbow": {
        "name": "Ribbon Wave (Rainbow)",
        "description": "Medium sine ribbons cycling smoothly through the full color spectrum",
        "module": "ribbon_wave",
        "class": "RibbonWaveRainbow",
    },
    "fireworks_classic": {
        "name": "Classic Fireworks",
        "description": "Traditional rockets bursting into peonies, rings, willows, and palms",
        "module": "fireworks_classic",
        "class": "FireworksClassic",
    },
    "fireworks_finale": {
        "name": "Fireworks Finale",
        "description": "Fast-paced barrage of oversized multi-color shells and crossettes",
        "module": "fireworks_finale",
        "class": "FireworksFinale",
    },
    "fireworks_puddles": {
        "name": "Firework Puddles",
        "description": "Slow liquid fireworks that splat, drip, and pool into glowing ripples",
        "module": "fireworks_puddles",
        "class": "FireworksPuddles",
    },
    "snowy_hills": {
        "name": "Snowy Hills",
        "description": "Falling snow piling up on rolling hills under a winter sky",
        "module": "snowy_hills",
        "class": "SnowyHills",
    },
    "merry_christmas": {
        "name": "Merry Christmas",
        "description": "Glowing holiday greeting with string lights and snow",
        "module": "merry_christmas",
        "class": "MerryChristmas",
    },
    "holiday_candy": {
        "name": "Holiday Candy",
        "description": "Bouncing peppermints and wrapped candies with Happy Holidays greeting",
        "module": "holiday_candy",
        "class": "HolidayCandy",
    },
    "bouncing_pumpkins": {
        "name": "Bouncing Pumpkins",
        "description": "Glowing jack-o'-lanterns bouncing with ember trails and sparks",
        "module": "bouncing_pumpkins",
        "class": "BouncingPumpkins",
    },
    "haunted_house": {
        "name": "Haunted House",
        "description": "Moonlit haunted house with flickering windows, bats, and fog",
        "module": "haunted_house",
        "class": "HauntedHouse",
    },
    "halloween_skull": {
        "name": "Happy Halloween Skull",
        "description": "Glowing skull with pulsing eyes, mist, and Happy Halloween greeting",
        "module": "halloween_skull",
        "class": "HalloweenSkull",
    },
    "tetris_demo": {
        "name": "Tetris Demo",
        "description": "CPU plays a continuous demo game of Tetris with score panel",
        "module": "tetris_demo",
        "class": "TetrisDemo",
    },
    "tetrimino_bounce": {
        "name": "Bouncing Tetriminos",
        "description": "Spinning Tetris pieces bouncing with trails and sparks",
        "module": "tetrimino_bounce",
        "class": "TetriminoBounce",
    },
    "tetris_rain": {
        "name": "Tetris Rain",
        "description": "Matrix-style rain made of falling tetrimino shapes",
        "module": "tetris_rain",
        "class": "TetrisRain",
    },
    "tetris_vs_cpu": {
        "name": "Tetris vs CPU",
        "description": "Interactive human vs CPU Tetris (Enter to play, Esc to exit)",
        "module": "tetris_vs_cpu",
        "class": "TetrisVsCpu",
        "interactive": True,
    },
    "typing_test": {
        "name": "Typing Speed Test",
        "description": "Interactive typing test with live WPM, today's best, and all-time best (Esc to exit)",
        "module": "typing_test",
        "class": "TypingTest",
        "interactive": True,
    },
    "deepseek_greeter": {
        "name": "DeepSeek Greeter",
        "description": "Short in-persona DeepSeek greeting (Esc to exit)",
        "module": "deepseek_greeter",
        "class": "DeepSeekGreeter",
        "interactive": True,
    },
    "deepseek_chat": {
        "name": "DeepSeek Chat",
        "description": "Chat with the DeepSeek persona bot (Esc to exit)",
        "module": "deepseek_chat_saver",
        "class": "DeepSeekChat",
        "interactive": True,
    },
    "deepseek_workspace": {
        "name": "DeepSeek Workspace",
        "description": "Coding workspace with shell, agent chat, usage/cost, and history (Esc to exit)",
        "module": "deepseek_workspace",
        "class": "DeepSeekWorkspace",
        "interactive": True,
    },
    "deepseek_adventure": {
        "name": "DeepSeek Adventure",
        "description": "Choose-your-own-adventure stories with presets and persistent sessions (Esc to exit)",
        "module": "deepseek_adventure",
        "class": "DeepSeekAdventure",
        "interactive": True,
    },
    "illustrated_adventure": {
        "name": "Illustrated Adventure",
        "description": "Choose-your-own illustrated adventure with Meta-generated pictures (Esc to exit)",
        "module": "illustrated_adventure",
        "class": "IllustratedAdventure",
        "interactive": True,
    },
}


def get_saver(name: str, width: int, height: int, **options):
    info = SAVERS.get(name) or SAVERS["retro_geometry"]
    module = importlib.import_module(f".{info['module']}", __name__)
    cls = getattr(module, info["class"])
    if options:
        params = inspect.signature(cls.__init__).parameters
        accepted = {k: v for k, v in options.items() if k in params}
        if accepted:
            return cls(width, height, **accepted)
    return cls(width, height)


def is_interactive(name: str) -> bool:
    return bool(SAVERS.get(name, {}).get("interactive", False))
