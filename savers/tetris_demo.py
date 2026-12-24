#!/usr/bin/env python3
"""Tetris Demo screensaver.

A CPU plays a continuous demo game of Tetris: it evaluates each placement
with a simple heuristic, animates the piece into position, clears lines with
a flash, and tracks a score in a small side panel.
"""

from __future__ import annotations

import random

import pygame

SHAPES = {
    "I": {"cells": ((0, 0), (1, 0), (2, 0), (3, 0)), "color": (0, 220, 225)},
    "O": {"cells": ((0, 0), (1, 0), (0, 1), (1, 1)), "color": (245, 220, 60)},
    "T": {"cells": ((0, 0), (1, 0), (2, 0), (1, 1)), "color": (175, 85, 240)},
    "S": {"cells": ((1, 0), (2, 0), (0, 1), (1, 1)), "color": (90, 220, 100)},
    "Z": {"cells": ((0, 0), (1, 0), (1, 1), (2, 1)), "color": (240, 75, 75)},
    "J": {"cells": ((0, 0), (0, 1), (1, 1), (2, 1)), "color": (70, 125, 250)},
    "L": {"cells": ((2, 0), (0, 1), (1, 1), (2, 1)), "color": (250, 150, 50)},
}


def _normalize(cells):
    min_x = min(x for x, _ in cells)
    min_y = min(y for _, y in cells)
    return tuple(sorted((x - min_x, y - min_y) for x, y in cells))


def _rotate_cw(cells):
    max_y = max(y for _, y in cells)
    return _normalize([(max_y - y, x) for x, y in cells])


def _rotations(cells):
    result = []
    current = _normalize(cells)
    for _ in range(4):
        if current not in result:
            result.append(current)
        current = _rotate_cw(current)
    return result


ROTATIONS = {name: _rotations(info["cells"]) for name, info in SHAPES.items()}


class TetrisDemo:
    """Self-playing Tetris demo with a simple placement AI."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        self.cols = 10
        self.rows = 20
        self.cell = max(8, int(min((height * 0.86) / self.rows, (width * 0.34) / self.cols)))
        self.board_w = self.cols * self.cell
        self.board_h = self.rows * self.cell
        self.board_x = (width - self.board_w) // 2
        self.board_y = (height - self.board_h) // 2

        self.bg = self._build_background()
        self.font_big = self._make_font(max(14, int(self.unit * 0.052)))
        self.font_small = self._make_font(max(10, int(self.unit * 0.032)))

        self.bag: list[str] = []
        self.board: list[list[tuple[int, int, int] | None]] = [
            [None] * self.cols for _ in range(self.rows)
        ]
        self.score = 0
        self.lines = 0
        self.pieces = 0
        self.frame = 0
        self.clear_rows: list[int] = []
        self.clear_timer = 0
        self.current: dict | None = None
        self.next_name = self._draw_from_bag()
        self._spawn()

    def _build_background(self) -> pygame.Surface:
        bg = pygame.Surface((self.width, self.height))
        top = (8, 10, 20)
        bottom = (14, 10, 26)
        bands = 28
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            y0 = band * self.height // bands
            y1 = (band + 1) * self.height // bands
            pygame.draw.rect(bg, color, pygame.Rect(0, y0, self.width, y1 - y0))
        return bg

    def _make_font(self, size: int):
        try:
            return pygame.font.SysFont("dejavusansmono,monospace", size, bold=True)
        except Exception:
            try:
                return pygame.font.Font(None, size)
            except Exception:
                return None

    def _draw_from_bag(self) -> str:
        if not self.bag:
            self.bag = list(SHAPES.keys())
            random.shuffle(self.bag)
        return self.bag.pop()

    def _spawn(self) -> None:
        name = self.next_name
        self.next_name = self._draw_from_bag()
        info = SHAPES[name]
        cells = ROTATIONS[name][0]
        x = self.cols // 2 - 2
        if self._collides(cells, x, 0):
            # Stack reached the top: reset for a fresh demo game.
            self._reset_board()
            x = self.cols // 2 - 2
        self.current = {
            "name": name,
            "color": info["color"],
            "rotations": ROTATIONS[name],
            "rot": 0,
            "cells": cells,
            "x": x,
            "y": -2,
        }
        self._choose_target(self.current)

    def _reset_board(self) -> None:
        self.board = [[None] * self.cols for _ in range(self.rows)]
        self.score = 0
        self.lines = 0
        self.pieces = 0
        self.bag = []
        self.next_name = self._draw_from_bag()

    def _collides(self, cells, x: int, y: int, board=None) -> bool:
        board = self.board if board is None else board
        for cx, cy in cells:
            bx, by = x + cx, y + cy
            if bx < 0 or bx >= self.cols or by >= self.rows:
                return True
            if by >= 0 and board[by][bx] is not None:
                return True
        return False

    def _drop_y(self, cells, x: int, y: int, board=None) -> int:
        board = self.board if board is None else board
        while not self._collides(cells, x, y + 1, board):
            y += 1
        return y

    def _evaluate(self, board) -> float:
        heights = [0] * self.cols
        holes = 0
        for c in range(self.cols):
            seen_block = False
            for r in range(self.rows):
                if board[r][c] is not None:
                    if not seen_block:
                        heights[c] = self.rows - r
                        seen_block = True
                elif seen_block:
                    holes += 1
        aggregate = sum(heights)
        bumpiness = sum(abs(heights[i] - heights[i + 1]) for i in range(self.cols - 1))
        max_height = max(heights) if heights else 0
        return -aggregate * 0.51 - holes * 0.78 - bumpiness * 0.18 - max_height * 0.4

    def _choose_target(self, piece: dict) -> None:
        best = None  # (score, rot, x, y)
        rotations = piece["rotations"]
        color = piece["color"]
        for rot_idx, cells in enumerate(rotations):
            for x in range(-2, self.cols):
                if self._collides(cells, x, 0):
                    continue
                y = self._drop_y(cells, x, 0)
                board = [row[:] for row in self.board]
                valid = True
                for cx, cy in cells:
                    bx, by = x + cx, y + cy
                    if bx < 0 or bx >= self.cols or by < 0 or by >= self.rows:
                        valid = False
                        break
                    board[by][bx] = color
                if not valid:
                    continue
                full_rows = [r for r in range(self.rows) if all(board[r][c] is not None for c in range(self.cols))]
                for r in sorted(full_rows, reverse=True):
                    del board[r]
                    board.insert(0, [None] * self.cols)
                score = self._evaluate(board) + len(full_rows) * 10.0 - abs(rot_idx - piece["rot"]) * 0.0001
                if best is None or score > best[0]:
                    best = (score, rot_idx, x, y)
        if best is None:
            self._reset_board()
            piece.update(
                rot=0,
                cells=piece["rotations"][0],
                x=self.cols // 2 - 2,
                y=-2,
                target_rot=0,
                target_x=self.cols // 2 - 2,
                target_y=self.rows - 2,
            )
            return
        _, target_rot, target_x, target_y = best
        piece["target_rot"] = target_rot
        piece["target_x"] = target_x
        piece["target_y"] = target_y

    def _lock_piece(self) -> None:
        p = self.current
        if p is None:
            return
        for cx, cy in p["cells"]:
            bx, by = p["x"] + cx, p["y"] + cy
            if 0 <= bx < self.cols and 0 <= by < self.rows:
                self.board[by][bx] = p["color"]
        self.pieces += 1
        self.current = None
        full = [r for r in range(self.rows) if all(self.board[r][c] is not None for c in range(self.cols))]
        if full:
            self.clear_rows = full
            self.clear_timer = 16
            gained = {1: 100, 2: 300, 3: 500, 4: 800}.get(len(full), len(full) * 200)
            self.score += gained
            self.lines += len(full)
        else:
            self._spawn()

    def _finish_clear(self) -> None:
        for r in sorted(self.clear_rows, reverse=True):
            del self.board[r]
            self.board.insert(0, [None] * self.cols)
        self.clear_rows = []
        self.clear_timer = 0
        self._spawn()

    def update(self) -> None:
        self.frame += 1
        if self.clear_timer > 0:
            self.clear_timer -= 1
            if self.clear_timer == 0:
                self._finish_clear()
            return

        if self.current is None:
            self._spawn()
            return

        p = self.current
        # Rotate toward the target rotation above the stack.
        if p["rot"] != p["target_rot"]:
            step = 1 if p["target_rot"] > p["rot"] else -1
            new_rot = p["rot"] + step
            new_cells = p["rotations"][new_rot]
            if not self._collides(new_cells, p["x"], p["y"]):
                p["rot"] = new_rot
                p["cells"] = new_cells
                return
        # Slide horizontally toward the target column.
        if p["x"] != p["target_x"]:
            step = 1 if p["target_x"] > p["x"] else -1
            if not self._collides(p["cells"], p["x"] + step, p["y"]):
                p["x"] += step
                return
        # Drop.
        if self.frame % 2 == 0:
            if not self._collides(p["cells"], p["x"], p["y"] + 1):
                p["y"] += 1
            else:
                self._lock_piece()

    def _draw_block(self, surface: pygame.Surface, x: int, y: int, color, size: int, flash=None) -> None:
        rect = pygame.Rect(x, y, size, size)
        if flash is not None:
            color = flash
        pygame.draw.rect(surface, color, rect)
        # Bevel highlight / shadow.
        light = tuple(min(255, c + 70) for c in color)
        dark = tuple(max(0, c - 65) for c in color)
        bevel = max(1, size // 8)
        pygame.draw.line(surface, light, (x + 1, y + 1), (x + size - 2, y + 1), bevel)
        pygame.draw.line(surface, light, (x + 1, y + 1), (x + 1, y + size - 2), bevel)
        pygame.draw.line(surface, dark, (x + 1, y + size - 2), (x + size - 2, y + size - 2), bevel)
        pygame.draw.line(surface, dark, (x + size - 2, y + 1), (x + size - 2, y + size - 2), bevel)
        pygame.draw.rect(surface, (0, 0, 0), rect, 1)

    def _draw_mini_piece(self, surface: pygame.Surface, name: str, cx: int, cy: int) -> None:
        cells = ROTATIONS[name][0]
        color = SHAPES[name]["color"]
        size = max(6, int(self.cell * 0.72))
        max_x = max(x for x, _ in cells) + 1
        max_y = max(y for _, y in cells) + 1
        ox = cx - (max_x * size) // 2
        oy = cy - (max_y * size) // 2
        for x, y in cells:
            self._draw_block(surface, ox + x * size, oy + y * size, color, size)

    def _draw_text(self, surface: pygame.Surface, text: str, x: int, y: int, font, color, center=False) -> None:
        if font is None:
            return
        img = font.render(text, True, color)
        if center:
            x -= img.get_width() // 2
        surface.blit(img, (x, y))

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))

        bx0, by0, cell = self.board_x, self.board_y, self.cell
        # Board backdrop and grid.
        pygame.draw.rect(surface, (5, 6, 14), pygame.Rect(bx0, by0, self.board_w, self.board_h))
        grid_color = (24, 28, 48)
        for c in range(1, self.cols):
            x = bx0 + c * cell
            pygame.draw.line(surface, grid_color, (x, by0), (x, by0 + self.board_h), 1)
        for r in range(1, self.rows):
            y = by0 + r * cell
            pygame.draw.line(surface, grid_color, (bx0, y), (bx0 + self.board_w, y), 1)

        # Placed blocks.
        for r in range(self.rows):
            for c in range(self.cols):
                color = self.board[r][c]
                if color is not None:
                    self._draw_block(surface, bx0 + c * cell, by0 + r * cell, color, cell)

        # Clearing rows flash.
        if self.clear_rows:
            flash_phase = (self.clear_timer % 6) / 6.0
            flash_color = (
                int(160 + 95 * flash_phase),
                int(200 + 55 * flash_phase),
                int(220 + 35 * flash_phase),
            )
            for r in self.clear_rows:
                row_rect = pygame.Rect(bx0, by0 + r * cell, self.board_w, cell)
                pygame.draw.rect(surface, flash_color, row_rect)
                for c in range(self.cols):
                    pygame.draw.rect(
                        surface,
                        (0, 0, 0),
                        pygame.Rect(bx0 + c * cell, by0 + r * cell, cell, cell),
                        1,
                    )

        # Ghost + active piece.
        p = self.current
        if p is not None:
            gy = self._drop_y(p["cells"], p["x"], p["y"])
            ghost_color = tuple(int(c * 0.28) for c in p["color"])
            for cx, cy in p["cells"]:
                bx, by = p["x"] + cx, gy + cy
                if 0 <= bx < self.cols and 0 <= by < self.rows:
                    rect = pygame.Rect(bx0 + bx * cell + 2, by0 + by * cell + 2, cell - 4, cell - 4)
                    pygame.draw.rect(surface, ghost_color, rect, max(1, cell // 9))
            for cx, cy in p["cells"]:
                bx, by = p["x"] + cx, p["y"] + cy
                if 0 <= bx < self.cols and 0 <= by < self.rows:
                    self._draw_block(surface, bx0 + bx * cell, by0 + by * cell, p["color"], cell)

        # Board border.
        pygame.draw.rect(surface, (90, 105, 160), pygame.Rect(bx0 - 2, by0 - 2, self.board_w + 4, self.board_h + 4), max(1, int(round(2 * self.scale))))

        # Side panel: left title, right next/score.
        left_x = max(8, bx0 - int(self.width * 0.16))
        right_x = min(self.width - int(self.width * 0.18), bx0 + self.board_w + int(self.width * 0.035))
        panel_w = bx0 - left_x - 10

        self._draw_text(surface, "TETRIS", left_x, by0, self.font_big, (235, 235, 250))
        self._draw_text(surface, "DEMO", left_x, by0 + int(self.unit * 0.075), self.font_big, (255, 180, 60))
        self._draw_text(surface, "CPU PLAYING", left_x, by0 + int(self.unit * 0.16), self.font_small, (120, 140, 190))
        self._draw_text(surface, f"LINES {self.lines}", left_x, by0 + int(self.unit * 0.30), self.font_small, (180, 195, 230))
        # Little colored blocks as decoration.
        y = by0 + int(self.unit * 0.40)
        row_names = list(SHAPES.keys())
        for i, name in enumerate(row_names):
            size = max(5, cell // 3)
            x = left_x + (i % 2) * (size * 2 + 6)
            yy = y + (i // 2) * (size * 2 + 4)
            self._draw_block(surface, x, yy, SHAPES[name]["color"], size)

        self._draw_text(surface, "NEXT", right_x, by0, self.font_small, (140, 160, 210))
        next_box = pygame.Rect(right_x, by0 + int(self.unit * 0.05), int(self.cell * 4.2), int(self.cell * 3.8))
        pygame.draw.rect(surface, (8, 10, 20), next_box)
        pygame.draw.rect(surface, (60, 75, 120), next_box, max(1, int(round(self.scale))))
        self._draw_mini_piece(surface, self.next_name, next_box.centerx, next_box.centery)
        self._draw_text(surface, "SCORE", right_x, by0 + int(self.unit * 0.34), self.font_small, (140, 160, 210))
        self._draw_text(surface, str(self.score), right_x, by0 + int(self.unit * 0.39), self.font_big, (240, 240, 255))
        self._draw_text(surface, f"PIECES {self.pieces}", right_x, by0 + int(self.unit * 0.51), self.font_small, (130, 145, 185))
