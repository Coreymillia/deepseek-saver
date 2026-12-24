#!/usr/bin/env python3
"""Tetris Rain screensaver.

A Matrix-style rain made of small falling tetrimino shapes: bright glowing
heads at the bottom of each stream with fading trails of shapes behind them.
"""

from __future__ import annotations

import math
import random

import pygame

SHAPES = {
    "I": (((0, 0), (1, 0), (2, 0), (3, 0)), (0, 225, 230)),
    "O": (((0, 0), (1, 0), (0, 1), (1, 1)), (245, 220, 60)),
    "T": (((0, 0), (1, 0), (2, 0), (1, 1)), (175, 85, 240)),
    "S": (((1, 0), (2, 0), (0, 1), (1, 1)), (90, 220, 100)),
    "Z": (((0, 0), (1, 0), (1, 1), (2, 1)), (240, 75, 75)),
    "J": (((0, 0), (0, 1), (1, 1), (2, 1)), (70, 125, 250)),
    "L": (((2, 0), (0, 1), (1, 1), (2, 1)), (250, 150, 50)),
}
SHAPE_NAMES = list(SHAPES.keys())
ROTATIONS: dict[str, list[tuple[tuple[int, int], ...]]] = {}
for _name, (_cells, _color) in SHAPES.items():
    _rots = []
    _cur = tuple(sorted(_cells))
    for _ in range(4):
        min_x = min(x for x, _ in _cur)
        min_y = min(y for _, y in _cur)
        _norm = tuple(sorted((x - min_x, y - min_y) for x, y in _cur))
        if _norm not in _rots:
            _rots.append(_norm)
        max_y = max(y for _, y in _norm)
        _cur = tuple((max_y - y, x) for x, y in _norm)
    ROTATIONS[_name] = _rots

HEAD_COLOR = (235, 255, 240)
HEAD_ACCENT = (150, 255, 180)


class TetrisRain:
    """Matrix rain built from falling tetrimino shapes."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        self.block = max(5, int(round(8.0 * self.scale)))
        glyph_w = self.block * 4 + max(10, int(round(14 * self.scale)))
        self.col_width = max(28, glyph_w)
        self.row_height = max(26, int(round(self.block * 4 + 14 * self.scale)))

        column_count = max(1, self.width // self.col_width + 1)
        self.x_margin = max(0, (self.width - column_count * self.col_width) // 2)
        self.total_rows = self.height // self.row_height + 3

        self.columns: list[dict] = []
        for i in range(column_count):
            x = self.x_margin + i * self.col_width
            self.columns.append(self._new_column(x))

    def _random_glyph(self) -> tuple[str, int, bool]:
        name = random.choice(SHAPE_NAMES)
        rot = random.randrange(len(ROTATIONS[name]))
        colored = random.random() < 0.10
        return (name, rot, colored)

    def _new_column(self, x: int) -> dict:
        length = random.randint(7, 16)
        head = random.uniform(-length, self.total_rows * 0.8)
        int_head = math.floor(head)
        rows = {
            row: self._random_glyph()
            for row in range(int_head - length + 1, int_head + 1)
        }
        return {
            "x": x,
            "head": head,
            "int_head": int_head,
            "length": length,
            "speed": random.uniform(0.06, 0.19),
            "rows": rows,
        }

    def update(self) -> None:
        for col in self.columns:
            col["head"] += col["speed"]
            new_head = math.floor(col["head"])
            if new_head != col["int_head"]:
                col["int_head"] = new_head
                col["rows"][new_head] = self._random_glyph()
                oldest = new_head - col["length"]
                for row in list(col["rows"]):
                    if row <= oldest:
                        del col["rows"][row]
            if col["int_head"] - col["length"] > self.total_rows:
                col.update(self._new_column(col["x"]))
            # Occasional reshuffle of a trail glyph.
            if random.random() < 0.07 and col["rows"]:
                row = random.choice(list(col["rows"]))
                col["rows"][row] = self._random_glyph()

    def _draw_glyph(self, surface: pygame.Surface, name: str, rot: int, x: int, y: int, color) -> None:
        cells = ROTATIONS[name][rot]
        block = self.block
        width = max(cx for cx, _ in cells) + 1
        height = max(cy for _, cy in cells) + 1
        ox = x + (4 - width) * block // 2
        oy = y + (4 - height) * block // 2
        gap = max(1, block // 6)
        for cx, cy in cells:
            rect = pygame.Rect(
                ox + cx * block + gap // 2,
                oy + cy * block + gap // 2,
                max(1, block - gap),
                max(1, block - gap),
            )
            pygame.draw.rect(surface, color, rect)
            if color[0] + color[1] + color[2] > 380:
                pygame.draw.rect(surface, (255, 255, 255), rect, 1)

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((0, 0, 0))

        for col in self.columns:
            head = col["head"]
            int_head = col["int_head"]
            length = col["length"]
            start_row = max(0, int_head - length + 1)
            end_row = min(self.total_rows - 1, int_head)

            for row in range(start_row, end_row + 1):
                glyph = col["rows"].get(row)
                if glyph is None:
                    glyph = self._random_glyph()
                    col["rows"][row] = glyph
                name, rot, colored = glyph
                y = row * self.row_height

                if row == int_head:
                    color = HEAD_COLOR if not colored else tuple(min(255, c + 90) for c in SHAPES[name][1])
                    self._draw_glyph(surface, name, rot, col["x"], y, color)
                    continue

                distance = head - row
                fade = 1.0 - (distance / length)
                if fade <= 0.05:
                    continue
                fade = min(1.0, fade)
                if colored:
                    base = SHAPES[name][1]
                    color = (
                        int((base[0] * 0.55 + 0) * fade),
                        int((base[1] * 0.55 + 20) * fade),
                        int((base[2] * 0.55 + 20) * fade),
                    )
                else:
                    color = (int(30 * fade), int(255 * fade), int(90 * fade))
                self._draw_glyph(surface, name, rot, col["x"], y, color)
