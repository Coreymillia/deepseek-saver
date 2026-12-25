#!/usr/bin/env python3
"""DeepSeek Greeter screensaver.

Text-only screensaver that asks DeepSeek for a short greeting in the selected
chat persona and displays it. Any key or mouse action dismisses it.
"""

from __future__ import annotations

import math
import sys
import threading
import time

import pygame

import config as appconfig
import ui_theme
from deepseek_chat import get_persona, request_greeting
from groq_chat import (
    DEFAULT_GROQ_MODEL,
    request_greeting as request_groq_greeting,
)

ACCENT = (0, 191, 255)
TEXT = (236, 242, 255)
DIM = (138, 154, 190)
LINE = (52, 72, 112)
BG_TOP = (10, 16, 34)
BG_BOTTOM = (3, 5, 14)


def apply_theme(theme_id: str) -> None:
    global ACCENT, TEXT, DIM, LINE, BG_TOP, BG_BOTTOM
    theme = ui_theme.get_theme(theme_id)
    ACCENT = theme["accent"]
    TEXT = theme["text"]
    DIM = theme["dim"]
    LINE = theme["line"]
    BG_TOP = theme["bg_top"]
    BG_BOTTOM = theme["bg_bottom"]


class DeepSeekGreeter:
    """Greets the user with a short DeepSeek reply in the configured persona."""

    interactive = True
    show_cursor = False

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        cfg = appconfig.load_config()
        self.provider = cfg.get("chat_provider", "deepseek")
        if self.provider not in ("deepseek", "groq"):
            self.provider = "deepseek"
        self.provider_name = "Groq" if self.provider == "groq" else "DeepSeek"
        self.persona = get_persona(cfg.get("deepseek_persona", "neutral"))
        if self.provider == "groq":
            self.api_key = cfg.get("groq_api_key", "")
            self.model = cfg.get("groq_model", DEFAULT_GROQ_MODEL)
        else:
            self.api_key = cfg.get("deepseek_api_key", "")
            self.model = "deepseek-flash"
        self.thinking = cfg.get("deepseek_thinking", "off")
        self.theme_id = ui_theme.normalize_theme(cfg.get("deepseek_theme"))
        apply_theme(self.theme_id)

        self._started = time.monotonic()
        self.time = 0.0
        self._result = None
        self._lock = threading.Lock()
        self._fonts: dict[tuple[int, bool, bool], object] = {}
        self._reply_text = ""
        self._lines: list[str] = []
        self._body_font = None
        self._line_h = 0
        self._reply_shown_at = 0.0
        self.error = ""

        self.bg = self._build_background()

        if not self.api_key:
            self.state = "unconfigured"
        else:
            self.state = "loading"
            thread = threading.Thread(target=self._fetch, daemon=True)
            thread.start()

    # --- setup / request ---
    def _fetch(self) -> None:
        if self.provider == "groq":
            result = request_groq_greeting(
                self.api_key,
                self.persona,
                thinking=self.thinking,
                model=self.model,
            )
        else:
            result = request_greeting(
                self.api_key,
                self.persona,
                thinking=self.thinking,
            )
        with self._lock:
            self._result = result

    def _build_background(self) -> pygame.Surface:
        bg = pygame.Surface((self.width, self.height))
        top = BG_TOP
        bottom = BG_BOTTOM
        bands = 40
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            y0 = band * self.height // bands
            y1 = (band + 1) * self.height // bands
            pygame.draw.rect(bg, color, pygame.Rect(0, y0, self.width, y1 - y0))
        return bg

    def _font(self, size: int, bold: bool = False, serif: bool = False):
        key = (size, bold, serif)
        font = self._fonts.get(key)
        if font is None:
            families = (
                "dejavuserif,georgia,timesnewroman"
                if serif
                else "dejavusans,arial,helvetica"
            )
            try:
                font = pygame.font.SysFont(families, size, bold=bold)
            except Exception:
                try:
                    font = pygame.font.Font(None, size)
                except Exception:
                    font = False
            self._fonts[key] = font
        return font or None

    @staticmethod
    def _wrap(text: str, font, max_width: int) -> list[str]:
        words = text.split()
        if not words or font is None:
            return []
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = word if not current else f"{current} {word}"
            if font.size(candidate)[0] <= max_width:
                current = candidate
                continue
            if current:
                lines.append(current)
                current = ""
            # Break very long words so they never overflow.
            while word and font.size(word)[0] > max_width:
                cut = len(word)
                while cut > 1 and font.size(word[:cut])[0] > max_width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            current = word
        if current:
            lines.append(current)
        return lines

    def _layout_reply(self, text: str) -> None:
        max_w = int(self.width * 0.76)
        max_h = int(self.height * 0.46)
        size = max(20, int(self.unit * 0.084))
        font = None
        lines: list[str] = []
        line_h = 0
        while size >= 14:
            font = self._font(size, bold=False, serif=True)
            lines = self._wrap(text, font, max_w)
            line_h = int((font.get_linesize() if font else size) * 1.22)
            if len(lines) <= 6 and len(lines) * line_h <= max_h:
                break
            size -= 2
        self._body_font = font
        self._lines = lines
        self._line_h = line_h

    # --- saver loop interface ---
    def handle_event(self, event) -> bool:
        """Only Esc dismisses the greeter."""
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return True
        return False

    def update(self) -> None:
        now = time.monotonic()
        self.time = now - self._started
        if self.state != "loading":
            return
        with self._lock:
            result = self._result
        if result is None:
            return
        if result.ok and result.reply.strip():
            self._reply_text = " ".join(result.reply.split())
            self._layout_reply(self._reply_text)
            self._reply_shown_at = now
            self.state = "greeting"
        else:
            self.error = result.message or f"{self.provider_name} request failed."
            self.state = "error"
            print(f"{self.provider_name} Greeter: {self.error}", file=sys.stderr)

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))
        if self.state == "greeting":
            self._draw_greeting(surface)
        elif self.state == "loading":
            self._draw_loading(surface)
        elif self.state == "unconfigured":
            self._draw_unconfigured(surface)
        else:
            self._draw_error(surface)

    # --- drawing ---
    def _draw_centered(self, surface, text, y, font, color, center_x=None):
        if font is None:
            return
        rendered = font.render(text, True, color)
        rect = rendered.get_rect()
        x = self.width // 2 if center_x is None else center_x
        rect.midtop = (int(x), int(y))
        surface.blit(rendered, rect)

    def _draw_persona_header(self, surface, y: int) -> None:
        size = max(14, int(self.unit * 0.048))
        font = self._font(size, bold=True)
        name = self.persona["name"].upper()
        self._draw_centered(surface, name, y, font, ACCENT)
        line_w = max(48, min(int(self.width * 0.12), 140))
        line_y = y + (font.get_height() if font else size) + max(8, int(10 * self.scale))
        pygame.draw.rect(
            surface,
            LINE,
            pygame.Rect(
                (self.width - line_w) // 2,
                line_y,
                line_w,
                max(2, int(2 * self.scale)),
            ),
        )

    def _draw_loading(self, surface) -> None:
        header_y = int(self.height * 0.36)
        self._draw_persona_header(surface, header_y)

        dot_font = self._font(max(24, int(self.unit * 0.10)), bold=True)
        count = int(self.time * 2.2) % 4
        dots = "." * count
        if dot_font is not None:
            rendered = dot_font.render(dots, True, DIM)
            rect = rendered.get_rect(center=(self.width // 2, int(self.height * 0.58)))
            surface.blit(rendered, rect)

    def _draw_greeting(self, surface) -> None:
        self._draw_persona_header(surface, int(self.height * 0.12))

        if not self._lines or self._body_font is None:
            return
        total_chars = sum(len(line) for line in self._lines)
        elapsed = max(0.0, time.monotonic() - self._reply_shown_at)
        visible = int(elapsed * 38) + 1
        visible = min(total_chars, visible)

        total_h = len(self._lines) * self._line_h
        start_y = int(self.height * 0.54) - total_h // 2
        remaining = visible
        for index, line in enumerate(self._lines):
            if remaining <= 0:
                break
            chunk = line[:remaining]
            remaining -= len(line)
            rendered = self._body_font.render(chunk, True, TEXT)
            rect = rendered.get_rect(midtop=(self.width // 2, start_y + index * self._line_h))
            surface.blit(rendered, rect)

    def _draw_sad_face(self, surface, cx: int, cy: int, radius: int) -> None:
        width = max(2, int(radius * 0.09))
        color = DIM
        pygame.draw.circle(surface, color, (cx, cy), radius, width)
        eye_r = max(2, int(radius * 0.11))
        eye_y = cy - int(radius * 0.28)
        eye_offset = int(radius * 0.32)
        pygame.draw.circle(surface, color, (cx - eye_offset, eye_y), eye_r)
        pygame.draw.circle(surface, color, (cx + eye_offset, eye_y), eye_r)

        mouth_r = radius * 0.52
        mouth_cy = cy + radius * 0.50
        points = []
        for i in range(25):
            angle = math.pi * (1.15 + 0.70 * i / 24)
            points.append(
                (
                    cx + mouth_r * math.cos(angle),
                    mouth_cy + mouth_r * 0.68 * math.sin(angle),
                )
            )
        pygame.draw.lines(surface, color, False, points, width)

    def _draw_sad_screen(self, surface, title: str, hint: str) -> None:
        radius = max(28, int(self.unit * 0.10))
        self._draw_sad_face(surface, self.width // 2, int(self.height * 0.34), radius)

        title_size = max(18, int(self.unit * 0.056))
        title_font = self._font(title_size, bold=True)
        self._draw_centered(
            surface, title, int(self.height * 0.55), title_font, TEXT
        )

        hint_size = max(11, int(self.unit * 0.030))
        hint_font = self._font(hint_size, bold=False)
        if hint_font is not None and hint:
            max_w = int(self.width * 0.82)
            lines = self._wrap(hint, hint_font, max_w)[:3]
            y = int(self.height * 0.68)
            line_h = int(hint_font.get_linesize() * 1.25)
            for line in lines:
                self._draw_centered(surface, line, y, hint_font, DIM)
                y += line_h

    def _draw_unconfigured(self, surface) -> None:
        self._draw_sad_screen(
            surface,
            f"{self.provider_name} is not configured.",
            "Run 'system-screensaver settings' to add your "
            f"{self.provider_name} API key.",
        )

    def _draw_error(self, surface) -> None:
        self._draw_sad_screen(
            surface,
            f"{self.provider_name} could not be reached.",
            self.error or "Check your API key and network connection.",
        )
