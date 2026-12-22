#!/usr/bin/env python3
"""Matrix Rain screensaver.

Inspired by the Waveshare glyph_rain examples, rebuilt with cached pygame
glyph rendering and a classic head-plus-fading-trail grid for efficiency at
desktop resolution.
"""

from __future__ import annotations

import math
import random

import pygame

GLYPHS = "0123456789ABCDEFabcdef!@#$%^&*()[]{}+-=<>?/\\|_~:;.,"


class MatrixRain:
    """Classic green falling glyph streams with a bright leading character."""

    trail_color = (0, 255, 70)
    head_color = (230, 255, 230)
    glyphs = GLYPHS

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        font_size = max(14, int(round(self.unit * 0.05)))
        self.font = pygame.font.Font(None, font_size)
        self.row_height = max(12, int(self.font.get_linesize() * 0.95))
        glyph_width = self.font.size("M")[0]
        self.col_width = max(10, int(round(glyph_width * 1.15)))
        self.total_rows = max(1, self.height // self.row_height + 2)
        column_count = max(1, self.width // self.col_width)
        self.x_margin = max(0, (self.width - column_count * self.col_width) // 2)

        self._trail_cache: dict[str, pygame.Surface] = {}
        self._head_cache: dict[str, pygame.Surface] = {}
        self._cache_glyph_surfaces()

        self.columns: list[dict] = []
        for i in range(column_count):
            x = self.x_margin + i * self.col_width
            self.columns.append(self._new_column(x))

    def _new_column(self, x: int) -> dict:
        length = random.randint(8, 17)
        head = random.uniform(-length, self.total_rows * 0.7)
        int_head = math.floor(head)
        rows = {
            row: random.choice(self.glyphs)
            for row in range(int_head - length + 1, int_head + 1)
        }
        return {
            "x": x,
            "head": head,
            "int_head": int_head,
            "length": length,
            "speed": random.uniform(0.055, 0.17),
            "rows": rows,
        }

    def _cache_glyph_surfaces(self) -> None:
        for char in self.glyphs:
            self._trail_cache[char] = self.font.render(
                char, True, self.trail_color
            ).convert_alpha()
            self._head_cache[char] = self.font.render(
                char, True, self.head_color
            ).convert_alpha()

    def update(self) -> None:
        for column in self.columns:
            column["head"] += column["speed"]
            new_int_head = math.floor(column["head"])
            if new_int_head != column["int_head"]:
                column["int_head"] = new_int_head
                column["rows"][new_int_head] = random.choice(self.glyphs)
                oldest = new_int_head - column["length"]
                for row in list(column["rows"]):
                    if row <= oldest:
                        del column["rows"][row]

            if column["int_head"] - column["length"] > self.total_rows:
                column.update(self._new_column(column["x"]))

            # Occasional shimmer as trail glyphs change.
            if random.random() < 0.08 and column["rows"]:
                row = random.choice(list(column["rows"]))
                column["rows"][row] = random.choice(self.glyphs)

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((0, 0, 0))

        for column in self.columns:
            head = column["head"]
            int_head = column["int_head"]
            length = column["length"]
            start_row = max(0, int_head - length + 1)
            end_row = min(self.total_rows - 1, int_head)

            for row in range(start_row, end_row + 1):
                char = column["rows"].get(row)
                if char is None:
                    char = random.choice(self.glyphs)
                    column["rows"][row] = char

                y = row * self.row_height
                if row == int_head:
                    glyph = self._head_cache[char]
                    glyph.set_alpha(255)
                    surface.blit(glyph, (column["x"], y))
                    continue

                distance = head - row
                fade = 1.0 - (distance / length)
                if fade <= 0.04:
                    continue
                alpha = int(235 * min(1.0, fade))
                glyph = self._trail_cache[char]
                glyph.set_alpha(alpha)
                surface.blit(glyph, (column["x"], y))
