#!/usr/bin/env python3
"""Interactive Tetris vs CPU screensaver.

Ported from the DaliCam Tetris game: CPU vs human on two boards with a
NEXT/HOLD panel, ghost piece, 7-bag randomizer, wall kicks, T-spin detection,
levels, and a DaliCam-style layout.

Starts with a CPU-vs-CPU demo. Press Enter (or click PLAY) to take over the
left board against the CPU. ESC exits the screensaver at any time.
"""

from __future__ import annotations

import math
import random
import time

import pygame

import config as appconfig

COLS = 10
ROWS = 20

# Base cells in the same order and 4x4 rotation space as DaliCam's tetris_screen.
BASE_PIECES = (
    ((0, 0), (1, 0), (2, 0), (3, 0)),  # I
    ((1, 0), (2, 0), (1, 1), (2, 1)),  # O
    ((1, 0), (0, 1), (1, 1), (2, 1)),  # T
    ((0, 0), (0, 1), (1, 1), (2, 1)),  # L
    ((2, 0), (0, 1), (1, 1), (2, 1)),  # J
    ((1, 0), (2, 0), (0, 1), (1, 1)),  # S
    ((0, 0), (1, 0), (1, 1), (2, 1)),  # Z
)

PIECE_COLORS = [
    (0, 220, 225),    # I cyan
    (245, 220, 60),   # O yellow
    (175, 85, 240),   # T purple
    (250, 150, 50),   # L orange
    (70, 125, 250),   # J blue
    (90, 220, 100),   # S green
    (240, 75, 75),    # Z red
]

ACTION_ORDER = (
    "left",
    "right",
    "soft_drop",
    "hard_drop",
    "rotate_cw",
    "rotate_ccw",
    "hold",
)
DAS_ACTIONS = ("left", "right", "soft_drop")
DAS_DELAY_FRAMES = 6
DAS_REPEAT_FRAMES = 2

BG_TOP = (8, 12, 24)
BG_BOTTOM = (16, 10, 28)
PANEL_FILL = (16, 22, 42)
PANEL_BORDER = (80, 100, 170)
BOARD_FILL = (8, 10, 22)
GRID_COLOR = (28, 34, 58)
TEXT_COLOR = (230, 235, 250)
TITLE_COLOR = (110, 190, 255)
GOLD_COLOR = (255, 210, 105)
DIM_TEXT = (140, 155, 195)


def rotate_cell(cell, rotation):
    x, y = cell
    for _ in range(rotation & 3):
        x, y = 3 - y, x
    return (x, y)


def piece_cell(ptype, rotation, index):
    return rotate_cell(BASE_PIECES[ptype][index], rotation)


def fall_interval_for(level: int) -> float:
    return max(0.12, 0.72 * (0.90 ** max(0, level - 1)))


def key_to_token(key: int) -> str:
    if key == pygame.K_LEFT:
        return "left"
    if key == pygame.K_RIGHT:
        return "right"
    if key == pygame.K_UP:
        return "up"
    if key == pygame.K_DOWN:
        return "down"
    if key == pygame.K_SPACE:
        return "space"
    if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
        return "enter"
    if key == pygame.K_TAB:
        return "tab"
    if key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
        return "shift"
    if key in (pygame.K_LCTRL, pygame.K_RCTRL):
        return "ctrl"
    if key in (pygame.K_LALT, pygame.K_RALT):
        return "alt"
    if pygame.K_a <= key <= pygame.K_z:
        return chr(key).lower()
    if pygame.K_0 <= key <= pygame.K_9:
        return chr(key)
    return ""


class _Player:
    """Single Tetris player (human or CPU), ported from DaliCam."""

    def __init__(self, cpu: bool, level: int = 1, seed: int | None = None) -> None:
        self.cpu = cpu
        self.board: list[list[int | None]] = [[None] * COLS for _ in range(ROWS)]
        self.current: dict | None = None
        self.next_type = -1
        self.hold_type = -1
        self.hold_used = False
        self.bag: list[int] = []
        self.bag_index = 7
        self.rng = random.Random(seed)
        self.start_level = max(1, min(15, level))
        self.level = self.start_level
        self.lines = 0
        self.game_over = False
        self.last_action_rotation = False
        self.fall_accum = 0.0
        self.lock_timer = 0.0
        self.ai_accum = 0.0
        self.target_x = 3
        self.target_rot = 0
        self.tspin_flash = 0.0
        self.spawn_next()

    # --- piece/board helpers ---
    def fits(self, ptype: int, rotation: int, x: int, y: int) -> bool:
        if ptype < 0 or ptype >= 7:
            return False
        for i in range(4):
            cx, cy = piece_cell(ptype, rotation, i)
            bx, by = x + cx, y + cy
            if bx < 0 or bx >= COLS or by >= ROWS:
                return False
            if by >= 0 and self.board[by][bx] is not None:
                return False
        return True

    def _take_bag(self) -> int:
        if self.bag_index >= 7:
            self.bag = list(range(7))
            self.rng.shuffle(self.bag)
            self.bag_index = 0
        value = self.bag[self.bag_index]
        self.bag_index += 1
        return value

    def spawn_next(self) -> None:
        if self.next_type < 0:
            self.next_type = self._take_bag()
        self.current = {"type": self.next_type, "x": 3, "y": 0, "rotation": 0}
        self.next_type = self._take_bag()
        self.hold_used = False
        self.fall_accum = 0.0
        self.lock_timer = 0.0
        self.ai_accum = 0.0
        self.last_action_rotation = False
        if not self.fits(self.current["type"], 0, 3, 0):
            self.game_over = True
            self.current = None
            return
        if self.cpu:
            self.choose_target()

    def ghost_y(self) -> int:
        if self.current is None:
            return 0
        p = self.current
        y = p["y"]
        while self.fits(p["type"], p["rotation"], p["x"], y + 1):
            y += 1
        return y

    def landing_y(self, ptype: int, rotation: int, x: int) -> int:
        y = 0
        while self.fits(ptype, rotation, x, y + 1):
            y += 1
        return y

    def evaluate_placement(self, ptype: int, rotation: int, x: int, y: int) -> float:
        board = [row[:] for row in self.board]
        for i in range(4):
            cx, cy = piece_cell(ptype, rotation, i)
            bx, by = x + cx, y + cy
            if 0 <= bx < COLS and 0 <= by < ROWS:
                board[by][bx] = ptype
        heights = [0] * COLS
        holes = 0
        for c in range(COLS):
            found = False
            height = 0
            for r in range(ROWS):
                if board[r][c] is not None:
                    if not found:
                        height = ROWS - r
                        found = True
                elif found:
                    holes += 1
            heights[c] = height
        aggregate = sum(heights)
        bumpiness = sum(abs(heights[i] - heights[i - 1]) for i in range(1, COLS))
        max_height = max(heights) if heights else 0
        completed = sum(
            1 for r in range(ROWS) if all(board[r][c] is not None for c in range(COLS))
        )
        return (
            completed * 760.0
            - aggregate * 5.0
            - holes * 34.0
            - bumpiness * 8.0
            - max_height * 4.0
        )

    def choose_target(self) -> None:
        if self.current is None:
            return
        ptype = self.current["type"]
        best_score = -1.0e9
        best_x = self.current["x"]
        best_rot = self.current["rotation"]
        for rot in range(4):
            for x in range(-3, COLS):
                if not self.fits(ptype, rot, x, 0):
                    continue
                if not any(0 <= x + piece_cell(ptype, rot, i)[0] < COLS for i in range(4)):
                    continue
                y = self.landing_y(ptype, rot, x)
                score = self.evaluate_placement(ptype, rot, x, y)
                if score > best_score:
                    best_score = score
                    best_x = x
                    best_rot = rot
        self.target_x = best_x
        self.target_rot = best_rot

    # --- movement/rotation/lock ---
    def move(self, dx: int, dy: int, clear_rotation: bool = False) -> bool:
        p = self.current
        if p is None or not self.fits(p["type"], p["rotation"], p["x"] + dx, p["y"] + dy):
            return False
        p["x"] += dx
        p["y"] += dy
        if dx != 0 or clear_rotation:
            self.last_action_rotation = False
        if self.lock_timer > 0.0:
            self.lock_timer = 0.0
        return True

    def rotate(self, direction: int) -> bool:
        p = self.current
        if p is None:
            return False
        if p["type"] == 1:  # O piece
            self.last_action_rotation = False
            return True
        kicks = (
            (0, 0), (-1, 0), (1, 0), (0, -1), (-1, -1),
            (1, -1), (-2, 0), (2, 0), (0, -2), (-2, -1),
            (2, -1),
        )
        new_rot = (p["rotation"] + (1 if direction > 0 else 3)) & 3
        for kx, ky in kicks:
            if self.fits(p["type"], new_rot, p["x"] + kx, p["y"] + ky):
                p["x"] += kx
                p["y"] += ky
                p["rotation"] = new_rot
                self.last_action_rotation = True
                if self.lock_timer > 0.0:
                    self.lock_timer = 0.0
                return True
        return False

    def _is_t_spin(self) -> bool:
        p = self.current
        if p is None or p["type"] != 2 or not self.last_action_rotation:
            return False
        cells = [piece_cell(p["type"], p["rotation"], i) for i in range(4)]
        center = None
        for i, c in enumerate(cells):
            neighbors = 0
            for j, other in enumerate(cells):
                if i != j and abs(c[0] - other[0]) + abs(c[1] - other[1]) == 1:
                    neighbors += 1
            if neighbors == 3:
                center = c
                break
        if center is None:
            return False
        cx = p["x"] + center[0]
        cy = p["y"] + center[1]
        corners = 0
        for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            bx, by = cx + dx, cy + dy
            if bx < 0 or bx >= COLS or by >= ROWS:
                corners += 1
            elif by >= 0 and self.board[by][bx] is not None:
                corners += 1
        return corners >= 3

    def lock(self) -> None:
        p = self.current
        if p is None:
            return
        t_spin = self._is_t_spin()
        for i in range(4):
            cx, cy = piece_cell(p["type"], p["rotation"], i)
            bx, by = p["x"] + cx, p["y"] + cy
            if 0 <= bx < COLS and 0 <= by < ROWS:
                self.board[by][bx] = p["type"]
        remaining = [
            row for row in self.board
            if not all(cell is not None for cell in row)
        ]
        cleared = ROWS - len(remaining)
        if cleared:
            self.board = [[None] * COLS for _ in range(cleared)] + remaining
        if t_spin:
            self.tspin_flash = 1.4
        self.lines += cleared
        self.level = min(15, self.start_level + self.lines // 10)
        self.current = None
        self.last_action_rotation = False
        self.spawn_next()

    def hold(self) -> bool:
        if self.game_over or self.current is None or self.hold_used:
            return False
        if self.hold_type < 0:
            self.hold_type = self.current["type"]
            self.spawn_next()
            self.hold_used = True
            return True
        swap_type = self.hold_type
        self.hold_type = self.current["type"]
        self.current = {"type": swap_type, "x": 3, "y": 0, "rotation": 0}
        self.hold_used = True
        self.fall_accum = 0.0
        self.lock_timer = 0.0
        self.last_action_rotation = False
        if not self.fits(swap_type, 0, 3, 0):
            self.game_over = True
            self.current = None
        elif self.cpu:
            self.choose_target()
        return True

    def hard_drop(self) -> None:
        p = self.current
        if p is None:
            return
        while self.fits(p["type"], p["rotation"], p["x"], p["y"] + 1):
            p["y"] += 1
        self.fall_accum = 0.0
        self.lock_timer = 0.0
        self.lock()

    def soft_drop(self) -> bool:
        if self.move(0, 1, True):
            self.fall_accum = 0.0
            return True
        return False

    def update(self, dt: float) -> None:
        if self.game_over or self.current is None:
            return
        if self.tspin_flash > 0.0:
            self.tspin_flash = max(0.0, self.tspin_flash - dt)

        if self.cpu:
            self.ai_accum += dt
            while self.ai_accum >= 0.045 and self.current is not None and not self.game_over:
                self.ai_accum -= 0.045
                p = self.current
                if p["rotation"] != self.target_rot:
                    diff = (self.target_rot - p["rotation"] + 4) & 3
                    if not self.rotate(-1 if diff == 3 else 1):
                        break
                elif p["x"] < self.target_x:
                    if not self.move(1, 0, True):
                        break
                elif p["x"] > self.target_x:
                    if not self.move(-1, 0, True):
                        break
                else:
                    self.ai_accum = 0.0
                    break

        p = self.current
        if p is None:
            return
        interval = fall_interval_for(self.level)
        gravity_interval = max(0.07, interval * 0.24) if self.cpu else interval
        if self.fits(p["type"], p["rotation"], p["x"], p["y"] + 1):
            self.lock_timer = 0.0
            self.fall_accum += dt
            if self.fall_accum >= gravity_interval:
                self.fall_accum %= gravity_interval
                p["y"] += 1
        else:
            self.fall_accum = 0.0
            self.lock_timer += dt
            if self.lock_timer >= (0.12 if self.cpu else 0.40):
                self.lock()


def _shade(color, factor: float):
    return tuple(max(0, min(255, int(c * factor))) for c in color)


class TetrisVsCpu:
    """Interactive Tetris vs CPU screensaver."""

    interactive = True

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        self._layout()
        self.bg = self._build_background()
        self.font_title = self._make_font(max(12, int(self.cell * 0.95)), bold=True)
        self.font_small = self._make_font(max(9, int(self.cell * 0.62)), bold=True)
        self.font_big = self._make_font(max(14, int(self.cell * 1.15)), bold=True)
        self.font_huge = self._make_font(max(18, int(self.cell * 1.55)), bold=True)
        self.font_button = self._make_font(max(11, int(self.cell * 0.78)), bold=True)

        cfg = appconfig.load_config()
        self.keys = {}
        for action in ACTION_ORDER:
            config_key = f"tetris_key_{action}"
            self.keys[action] = cfg.get(
                config_key, appconfig.TETRIS_KEY_DEFAULTS.get(config_key, "")
            )
        self.token_to_action: dict[str, str] = {}
        for action in ACTION_ORDER:
            token = self.keys[action]
            if token and token not in self.token_to_action:
                self.token_to_action[token] = action

        self._last_update = time.monotonic()
        self.held_action: str | None = None
        self.held_token: str | None = None
        self.held_frames = 0
        self.play_rect: pygame.Rect | None = None
        self.mode = "demo"
        self.human_won = False
        self.human = _Player(True, seed=random.randrange(1, 2**32))
        self.cpu = _Player(True, seed=random.randrange(1, 2**32))

        try:
            pygame.key.set_repeat(0)
        except Exception:
            pass

    # --- layout / fonts / background ---
    def _layout(self) -> None:
        W, H = self.width, self.height
        bottom_bar_h = max(24, int(round(H * 0.07)))
        bottom_margin = max(4, int(round(H * 0.012)))
        gap = max(6, int(round(W * 0.012)))
        max_cell_h = max(6, int((H - bottom_bar_h - bottom_margin * 2 - 12) / ROWS))
        max_cell_w = max(6, int((W * 0.94 - 3 * gap) / 38.0))
        self.cell = max(6, min(max_cell_h, max_cell_w))
        self.board_w = self.cell * COLS
        self.board_h = self.cell * ROWS

        self.left_panel_w = int(self.board_w * 0.92)
        self.right_panel_w = int(self.board_w * 1.0)
        total_w = (
            self.left_panel_w + gap + self.board_w + gap + self.board_w + gap
            + self.right_panel_w
        )
        margin = max(4, (W - total_w) // 2)
        self.left_panel_x = margin
        self.human_board_x = self.left_panel_x + self.left_panel_w + gap
        self.cpu_board_x = self.human_board_x + self.board_w + gap
        self.right_panel_x = self.cpu_board_x + self.board_w + gap

        self.bar_x = margin
        self.bar_w = W - margin * 2
        self.bar_y = H - bottom_bar_h - bottom_margin
        self.bar_h = bottom_bar_h

        available_bottom = self.bar_y - 6
        self.board_y = max(4, (available_bottom - self.board_h) // 2)
        panel_drop = min(8, max(3, int(self.cell * 0.4)))
        self.panel_y = max(3, self.board_y - panel_drop)
        self.panel_h = min(
            self.board_h + (self.board_y - self.panel_y) * 2,
            self.bar_y - self.panel_y - 4,
        )

    def _build_background(self) -> pygame.Surface:
        bg = pygame.Surface((self.width, self.height))
        bands = 30
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * t) for i in range(3))
            y0 = band * self.height // bands
            y1 = (band + 1) * self.height // bands
            pygame.draw.rect(bg, color, pygame.Rect(0, 0, self.width, y1 - y0))
        return bg

    def _make_font(self, size: int, bold: bool = True):
        try:
            pygame.font.init()
            return pygame.font.SysFont("dejavusansmono,monospace", size, bold=bold)
        except Exception:
            try:
                return pygame.font.Font(None, size)
            except Exception:
                return None

    # --- mode control ---
    def _start_demo(self) -> None:
        self.mode = "demo"
        self.human = _Player(True, seed=random.randrange(1, 2**32))
        self.cpu = _Player(True, seed=random.randrange(1, 2**32))
        self._clear_held()

    def _start_game(self) -> None:
        self.mode = "playing"
        self.human_won = False
        self.human = _Player(False, seed=random.randrange(1, 2**32))
        self.cpu = _Player(True, seed=random.randrange(1, 2**32))
        self._clear_held()

    def _clear_held(self) -> None:
        self.held_action = None
        self.held_token = None
        self.held_frames = 0

    def _check_game_over(self) -> None:
        if self.mode != "playing":
            return
        if self.human.game_over or self.cpu.game_over:
            self.human_won = self.cpu.game_over and not self.human.game_over
            self.mode = "gameover"
            self._clear_held()
            self.play_rect = None

    def _perform_action(self, action: str) -> None:
        human = self.human
        if human.game_over:
            return
        if action == "left":
            human.move(-1, 0, True)
        elif action == "right":
            human.move(1, 0, True)
        elif action == "soft_drop":
            human.soft_drop()
        elif action == "hard_drop":
            human.hard_drop()
        elif action == "rotate_cw":
            human.rotate(1)
        elif action == "rotate_ccw":
            human.rotate(-1)
        elif action == "hold":
            human.hold()

    # --- event handling ---
    def handle_event(self, event) -> bool:
        """Return True to exit the screensaver (ESC)."""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return True
            if self.mode in ("demo", "gameover"):
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    self._start_game()
                return False
            if self.mode == "playing":
                token = key_to_token(event.key)
                action = self.token_to_action.get(token)
                if action:
                    if action in DAS_ACTIONS:
                        self._perform_action(action)
                        self.held_action = action
                        self.held_token = token
                        self.held_frames = 0
                    else:
                        self._perform_action(action)
                    self._check_game_over()
            return False

        if event.type == pygame.KEYUP:
            if self.held_token is not None:
                if key_to_token(event.key) == self.held_token:
                    self._clear_held()
            return False

        if event.type == pygame.MOUSEBUTTONDOWN:
            if (
                event.button == 1
                and self.mode in ("demo", "gameover")
                and self.play_rect is not None
                and self.play_rect.collidepoint(event.pos)
            ):
                self._start_game()
            return False

        return False

    # --- update ---
    def update(self, dt: float | None = None) -> None:
        if dt is None:
            now = time.monotonic()
            dt = min(0.1, max(0.0, now - self._last_update))
            self._last_update = now
        if dt <= 0.0:
            return

        if self.mode == "demo":
            self.human.update(dt)
            self.cpu.update(dt)
            if self.human.game_over or self.cpu.game_over:
                self._start_demo()
            return

        if self.mode == "playing":
            if self.held_action is not None:
                self.held_frames += 1
                if (
                    self.held_frames >= DAS_DELAY_FRAMES
                    and (self.held_frames - DAS_DELAY_FRAMES) % DAS_REPEAT_FRAMES == 0
                ):
                    self._perform_action(self.held_action)
                    self._check_game_over()
                    if self.mode != "playing":
                        return
            self.human.update(dt)
            self.cpu.update(dt)
            self._check_game_over()

    # --- drawing helpers ---
    def _draw_block(self, surface, x: int, y: int, size: int, color, dim: bool = False) -> None:
        fill = _shade(color, 0.55) if dim else color
        rect = pygame.Rect(x, y, size, size)
        pygame.draw.rect(surface, fill, rect)
        if size >= 4:
            light = _shade(fill, 1.3)
            dark = _shade(fill, 0.55)
            bevel = max(1, size // 10)
            pygame.draw.line(surface, light, (x, y), (x + size - 1, y), bevel)
            pygame.draw.line(surface, light, (x, y), (x, y + size - 1), bevel)
            pygame.draw.line(surface, dark, (x, y + size - 1), (x + size - 1, y + size - 1), bevel)
            pygame.draw.line(surface, dark, (x + size - 1, y), (x + size - 1, y + size - 1), bevel)

    def _draw_ghost_block(self, surface, x: int, y: int, size: int, color) -> None:
        rect = pygame.Rect(x, y, size, size)
        pygame.draw.rect(surface, _shade(color, 0.28), rect)
        pygame.draw.rect(surface, _shade(color, 0.75), rect, max(1, size // 10))

    def _draw_panel(self, surface, x: int, y: int, w: int, h: int) -> None:
        border = max(1, int(round(self.scale)))
        pygame.draw.rect(surface, PANEL_FILL, pygame.Rect(x, y, w, h))
        pygame.draw.rect(surface, PANEL_BORDER, pygame.Rect(x, y, w, h), border)

    def _draw_text(self, surface, text: str, font, color, x: int, y: int) -> None:
        if font is None:
            return
        img = font.render(str(text), True, color)
        surface.blit(img, (x, y))

    def _draw_centered(self, surface, text: str, font, color, cx: int, cy: int) -> None:
        if font is None:
            return
        img = font.render(str(text), True, color)
        surface.blit(img, img.get_rect(center=(cx, cy)))

    def _draw_preview(self, surface, ptype: int, rect: pygame.Rect, dim: bool = False) -> None:
        if ptype is None or ptype < 0:
            return
        cells = [piece_cell(ptype, 0, i) for i in range(4)]
        min_x = min(c[0] for c in cells)
        max_x = max(c[0] for c in cells)
        min_y = min(c[1] for c in cells)
        max_y = max(c[1] for c in cells)
        w_cells = max_x - min_x + 1
        h_cells = max_y - min_y + 1
        pc = max(3, min((rect.w - 10) // w_cells, (rect.h - 10) // h_cells, self.cell))
        piece_w = w_cells * pc
        piece_h = h_cells * pc
        ox = rect.x + (rect.w - piece_w) // 2
        oy = rect.y + (rect.h - piece_h) // 2
        color = PIECE_COLORS[ptype]
        for cx, cy in cells:
            self._draw_block(
                surface,
                ox + (cx - min_x) * pc,
                oy + (cy - min_y) * pc,
                pc,
                color,
                dim,
            )

    def _draw_board(self, surface, player: _Player, board_x: int, show_ghost: bool) -> None:
        cell = self.cell
        by0 = self.board_y
        border = max(1, int(round(self.scale * 1.5)))
        outer = pygame.Rect(
            board_x - border * 2,
            by0 - border * 2,
            self.board_w + border * 4,
            self.board_h + border * 4,
        )
        pygame.draw.rect(surface, PANEL_BORDER, outer, border)
        pygame.draw.rect(surface, BOARD_FILL, pygame.Rect(board_x, by0, self.board_w, self.board_h))
        for c in range(1, COLS):
            x = board_x + c * cell
            pygame.draw.line(surface, GRID_COLOR, (x, by0), (x, by0 + self.board_h), 1)
        for r in range(1, ROWS):
            y = by0 + r * cell
            pygame.draw.line(surface, GRID_COLOR, (board_x, y), (board_x + self.board_w, y), 1)

        for r in range(ROWS):
            for c in range(COLS):
                ptype = player.board[r][c]
                if ptype is not None:
                    self._draw_block(
                        surface,
                        board_x + c * cell,
                        by0 + r * cell,
                        cell,
                        PIECE_COLORS[ptype],
                    )

        if show_ghost and player.current is not None and not player.game_over:
            p = player.current
            gy = player.ghost_y()
            color = PIECE_COLORS[p["type"]]
            for i in range(4):
                cx, cy = piece_cell(p["type"], p["rotation"], i)
                bx, by = p["x"] + cx, gy + cy
                if 0 <= bx < COLS and 0 <= by < ROWS:
                    if by == p["y"] + cy:
                        continue
                    self._draw_ghost_block(
                        surface, board_x + bx * cell, by0 + by * cell, cell, color
                    )

        if player.current is not None and not player.game_over:
            p = player.current
            color = PIECE_COLORS[p["type"]]
            for i in range(4):
                cx, cy = piece_cell(p["type"], p["rotation"], i)
                bx, by = p["x"] + cx, p["y"] + cy
                if 0 <= bx < COLS and 0 <= by < ROWS:
                    self._draw_block(
                        surface, board_x + bx * cell, by0 + by * cell, cell, color
                    )

    def _draw_left_panel(self, surface) -> None:
        x, y, w, h = self.left_panel_x, self.panel_y, self.left_panel_w, self.panel_h
        self._draw_panel(surface, x, y, w, h)
        cx = x + w // 2
        small_h = self.font_small.get_height() if self.font_small else 12
        title_h = self.font_title.get_height() if self.font_title else 18
        cy = y + 14

        self._draw_centered(surface, "TETRIS", self.font_title, TITLE_COLOR, cx, cy + title_h // 2)
        cy += title_h + 14

        self._draw_centered(surface, "NEXT", self.font_small, TEXT_COLOR, cx, cy + small_h // 2)
        cy += small_h + 4
        box_h = max(34, int(self.cell * 2.7))
        box_w = w - 24
        next_rect = pygame.Rect(x + 12, cy, box_w, box_h)
        pygame.draw.rect(surface, BOARD_FILL, next_rect)
        pygame.draw.rect(surface, PANEL_BORDER, next_rect, max(1, int(round(self.scale))))
        self._draw_preview(surface, self.human.next_type, next_rect)
        cy += box_h + 14

        self._draw_centered(surface, "HOLD", self.font_small, TEXT_COLOR, cx, cy + small_h // 2)
        cy += small_h + 4
        hold_rect = pygame.Rect(x + 12, cy, box_w, box_h)
        pygame.draw.rect(surface, BOARD_FILL, hold_rect)
        pygame.draw.rect(surface, PANEL_BORDER, hold_rect, max(1, int(round(self.scale))))
        self._draw_preview(surface, self.human.hold_type, hold_rect, dim=self.human.hold_used)
        cy += box_h + 14

        if self.human.tspin_flash > 0.0:
            flash = 0.6 + 0.4 * abs(math.sin(self.human.tspin_flash * 12.0))
            color = (
                int(255 * flash),
                int(225 * flash),
                int(90 * flash),
            )
            self._draw_centered(surface, "T-SPIN", self.font_small, color, cx, cy + small_h // 2)

    def _draw_right_panel(self, surface) -> None:
        x, y, w, h = self.right_panel_x, self.panel_y, self.right_panel_w, self.panel_h
        self._draw_panel(surface, x, y, w, h)
        tx = x + 14
        title_h = self.font_title.get_height() if self.font_title else 18
        small_h = self.font_small.get_height() if self.font_small else 12
        big_h = self.font_big.get_height() if self.font_big else 22
        cy = y + 14

        def section(label: str, lines: int, level: int) -> None:
            nonlocal cy
            self._draw_text(surface, label, self.font_title, TITLE_COLOR, tx, cy)
            cy += title_h + 8
            self._draw_text(surface, "LINES", self.font_small, TEXT_COLOR, tx, cy)
            cy += small_h + 2
            self._draw_text(surface, str(lines), self.font_big, TEXT_COLOR, tx, cy)
            cy += big_h + 10
            self._draw_text(surface, "LEVEL", self.font_small, TEXT_COLOR, tx, cy)
            cy += small_h + 2
            self._draw_text(surface, str(level), self.font_big, TEXT_COLOR, tx, cy)
            cy += big_h + 20

        section("YOU", self.human.lines, self.human.level)
        section("CPU", self.cpu.lines, self.cpu.level)

    def _draw_demo_bar(self, surface) -> None:
        rect = pygame.Rect(self.bar_x, self.bar_y, self.bar_w, self.bar_h)
        self._draw_panel(surface, rect.x, rect.y, rect.w, rect.h)
        cy = rect.centery
        self._draw_text(surface, "CPU DEMO", self.font_button, GOLD_COLOR, rect.x + 12, cy - (self.font_button.get_height() // 2 if self.font_button else 8))
        hint = "ENTER or click PLAY to start  •  ESC: exit"
        self._draw_centered(surface, hint, self.font_small, DIM_TEXT, rect.centerx, cy)
        btn_w = max(76, (self.font_button.size("PLAY")[0] if self.font_button else 36) + 28)
        btn_h = max(18, rect.h - 10)
        btn = pygame.Rect(rect.right - btn_w - 8, rect.y + (rect.h - btn_h) // 2, btn_w, btn_h)
        pygame.draw.rect(surface, GOLD_COLOR, btn)
        pygame.draw.rect(surface, (255, 240, 190), btn, max(1, int(round(self.scale))))
        self._draw_centered(surface, "PLAY", self.font_button, (25, 20, 10), btn.centerx, btn.centery)
        self.play_rect = btn

    def _draw_playing_bar(self, surface) -> None:
        rect = pygame.Rect(self.bar_x, self.bar_y, self.bar_w, self.bar_h)
        self._draw_panel(surface, rect.x, rect.y, rect.w, rect.h)
        label = lambda token: appconfig.format_key_token(token)
        text = (
            f"{label(self.keys['left'])} {label(self.keys['right'])} Move   "
            f"{label(self.keys['soft_drop'])} Soft drop   "
            f"{label(self.keys['rotate_cw'])}/{label(self.keys['rotate_ccw'])} Rotate   "
            f"{label(self.keys['hard_drop'])} Hard drop   "
            f"{label(self.keys['hold'])} Hold   ESC Exit"
        )
        self._draw_centered(surface, text, self.font_small, DIM_TEXT, rect.centerx, rect.centery)

    def _draw_game_over(self, surface) -> None:
        overlay = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 195))
        surface.blit(overlay, (0, 0))
        panel_w = min(int(self.width * 0.58), 520)
        panel_h = min(int(self.height * 0.66), 300)
        px = (self.width - panel_w) // 2
        py = (self.height - panel_h) // 2
        self._draw_panel(surface, px, py, panel_w, panel_h)
        cx = px + panel_w // 2
        title_h = self.font_huge.get_height() if self.font_huge else 30
        small_h = self.font_small.get_height() if self.font_small else 12
        big_h = self.font_big.get_height() if self.font_big else 20

        cy = py + 28
        title = "YOU WIN!" if self.human_won else "GAME OVER"
        title_color = GOLD_COLOR if self.human_won else (255, 110, 110)
        self._draw_centered(surface, title, self.font_huge, title_color, cx, cy + title_h // 2)
        cy += title_h + 18
        result = "CPU topped out" if self.human_won else "You topped out"
        self._draw_centered(surface, result, self.font_big, TEXT_COLOR, cx, cy + big_h // 2)
        cy += big_h + 14
        lines = f"You: {self.human.lines} lines   CPU: {self.cpu.lines} lines"
        self._draw_centered(surface, lines, self.font_small, DIM_TEXT, cx, cy + small_h // 2)
        cy += small_h + 18
        hint = "ENTER: play again   •   ESC: exit"
        self._draw_centered(surface, hint, self.font_small, DIM_TEXT, cx, cy + small_h // 2)
        cy += small_h + 20

        btn_w = max(120, (self.font_button.size("PLAY AGAIN")[0] if self.font_button else 90) + 32)
        btn_h = max(24, (self.font_button.get_height() if self.font_button else 14) + 12)
        btn = pygame.Rect(cx - btn_w // 2, min(cy, py + panel_h - btn_h - 16), btn_w, btn_h)
        pygame.draw.rect(surface, GOLD_COLOR, btn)
        pygame.draw.rect(surface, (255, 240, 190), btn, max(1, int(round(self.scale))))
        self._draw_centered(surface, "PLAY AGAIN", self.font_button, (25, 20, 10), btn.centerx, btn.centery)
        self.play_rect = btn

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))
        self._draw_board(surface, self.human, self.human_board_x, True)
        self._draw_board(surface, self.cpu, self.cpu_board_x, False)
        self._draw_left_panel(surface)
        self._draw_right_panel(surface)
        self.play_rect = None
        if self.mode == "demo":
            self._draw_demo_bar(surface)
        elif self.mode == "playing":
            self._draw_playing_bar(surface)
        elif self.mode == "gameover":
            self._draw_game_over(surface)
