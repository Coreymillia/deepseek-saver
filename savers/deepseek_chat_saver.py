#!/usr/bin/env python3
"""Interactive DeepSeek Chat screensaver.

Opens in the active persisted chat session (or greets in a fresh one), allows
multi-turn chat in the selected persona, and supports resuming saved sessions.
Only Esc exits (or closes the sessions overlay).
"""

from __future__ import annotations

import math
import sys
import threading
import time
from datetime import datetime

import pygame

import chat_sessions
import config as appconfig
from deepseek_chat import (
    GreetingResult,
    get_persona,
    request_greeting,
    send_chat_request,
)

ACCENT = (0, 191, 255)
TEXT = (236, 242, 255)
DIM = (138, 154, 190)
LINE = (52, 72, 112)
INPUT_BG = (12, 18, 36)
USER_BG = (18, 78, 124)
USER_BORDER = (0, 150, 210)
ASSIST_BG = (24, 32, 56)
ASSIST_BORDER = (56, 76, 118)
ERROR_BG = (64, 24, 34)
ERROR_BORDER = (162, 62, 84)
ERROR_TEXT = (255, 186, 196)


class DeepSeekChat:
    """Multi-turn chat with the DeepSeek persona bot."""

    interactive = True
    show_cursor = True
    MAX_INPUT_LEN = 300

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        cfg = appconfig.load_config()
        self.persona = get_persona(cfg.get("deepseek_persona", "neutral"))
        self.api_key = cfg.get("deepseek_api_key", "")
        self.thinking = cfg.get("deepseek_thinking", "off")

        self._started = time.monotonic()
        self.time = 0.0
        self._result = None
        self._lock = threading.Lock()
        self._request_seq = 0
        self.busy = False
        self.state = "unconfigured" if not self.api_key else "chat"

        self._fonts: dict[tuple[int, bool, bool], object] = {}
        self.bg = self._build_background()

        margin_x = int(self.width * 0.05)
        self.margin_x = margin_x
        self.pad_x = max(8, int(12 * self.scale))
        self.pad_y = max(5, int(7 * self.scale))
        self.bubble_gap = max(6, int(9 * self.scale))
        self.bubble_radius = max(6, int(10 * self.scale))

        self.header_font = self._font(max(15, int(self.unit * 0.050)), bold=True)
        self.hint_font = self._font(max(9, int(self.unit * 0.022)), bold=False)
        self.msg_font = self._font(max(12, int(self.unit * 0.038)), bold=False)
        self.input_font = self._font(max(12, int(self.unit * 0.038)), bold=False)
        self.button_font = self._font(max(10, int(self.unit * 0.027)), bold=True)
        self.title_font = self._font(max(17, int(self.unit * 0.055)), bold=True)
        self.hint_big_font = self._font(max(10, int(self.unit * 0.029)), bold=False)

        self.line_h = int(
            (self.msg_font.get_linesize() if self.msg_font else 20) * 1.18
        )
        self.max_bubble_text_w = max(120, int(self.width * 0.64) - self.pad_x * 2)

        top = max(12, int(self.height * 0.04))
        self.header_top = top
        header_h = self.header_font.get_height() if self.header_font else 24
        self.header_h = header_h
        line_y = top + header_h + max(6, int(8 * self.scale))
        self.header_bottom = line_y + max(8, int(10 * self.scale))

        button_h = max(24, min(36, header_h + 4))
        button_y = top + (header_h - button_h) // 2
        btn_pad = max(7, int(9 * self.scale))
        new_w = max(
            44,
            (self.button_font.size("NEW")[0] if self.button_font else 30)
            + btn_pad * 2,
        )
        sessions_w = max(
            72,
            (self.button_font.size("SESSIONS")[0] if self.button_font else 60)
            + btn_pad * 2,
        )
        btn_gap = max(6, int(8 * self.scale))
        self.new_rect = pygame.Rect(
            self.width - margin_x - new_w, button_y, new_w, button_h
        )
        self.sessions_rect = pygame.Rect(
            self.new_rect.x - btn_gap - sessions_w, button_y, sessions_w, button_h
        )

        input_h = max(38, int(self.unit * 0.105))
        bottom = self.height - max(12, int(self.height * 0.04))
        self.send_w = max(70, int(self.width * 0.12))
        gap = max(8, int(10 * self.scale))
        input_w = self.width - margin_x * 2 - self.send_w - gap
        self.input_rect = pygame.Rect(margin_x, bottom - input_h, input_w, input_h)
        self.send_rect = pygame.Rect(
            self.input_rect.right + gap, self.input_rect.y, self.send_w, input_h
        )
        self.chat_top = self.header_bottom
        self.chat_bottom = self.input_rect.y - max(8, int(12 * self.scale))

        self.messages: list[dict] = []
        self.input_text = ""
        self.scroll_up = 0  # pixels scrolled up from the latest message

        self.overlay_open = False
        self.session_list_scroll = 0
        self._session_rows: list[tuple[pygame.Rect, str]] = []
        self._overlay_panel = pygame.Rect(0, 0, 0, 0)
        self._session_visible_rows = 5

        # Load the persistent active session (or create one).
        self.store = chat_sessions.load_store()
        active = None
        active_id = self.store.get("active_id")
        if active_id:
            for candidate in self.store.get("sessions", []):
                if candidate.get("id") == active_id:
                    active = candidate
                    break
        if active is None:
            active = chat_sessions.create_session(
                self.store, self.persona.get("id", "")
            )
        self.session = active
        for msg in self.session.get("messages", []):
            if (
                msg.get("role") in ("user", "assistant")
                and isinstance(msg.get("content"), str)
                and msg.get("content")
            ):
                self._add_message(msg["role"], msg["content"], persist=False)

        if self.api_key and not self.messages:
            self._start_request(
                "greeting",
                lambda: request_greeting(
                    self.api_key, self.persona, thinking=self.thinking
                ),
            )

    # --- setup / request ---
    def _build_background(self) -> pygame.Surface:
        bg = pygame.Surface((self.width, self.height))
        top = (10, 16, 34)
        bottom = (3, 5, 14)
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
        lines: list[str] = []
        if font is None:
            return [text] if text else []
        for para in text.splitlines() or [""]:
            words = para.split()
            if not words:
                lines.append("")
                continue
            current = ""
            for word in words:
                candidate = word if not current else f"{current} {word}"
                if font.size(candidate)[0] <= max_width:
                    current = candidate
                    continue
                if current:
                    lines.append(current)
                    current = ""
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

    def _layout_message(self, msg: dict) -> None:
        msg["_lines"] = self._wrap(
            msg.get("content", ""), self.msg_font, self.max_bubble_text_w
        ) or [""]

    def _add_message(self, role: str, content: str, persist: bool = True) -> None:
        msg = {"role": role, "content": content}
        self._layout_message(msg)
        self.messages.append(msg)
        if persist and role in ("user", "assistant") and self.session is not None:
            self.session.setdefault("messages", []).append(
                {"role": role, "content": content}
            )
            self.session["updated"] = time.time()
            chat_sessions.save_store(self.store)

    def _cancel_pending(self) -> None:
        with self._lock:
            self._request_seq += 1
            self._result = None
        self.busy = False

    def _start_request(self, kind: str, fn) -> None:
        with self._lock:
            self._request_seq += 1
            seq = self._request_seq
            self._result = None
        self.busy = True

        def run() -> None:
            try:
                result = fn()
            except Exception as exc:  # noqa: BLE001 - network errors vary
                result = GreetingResult(False, f"DeepSeek request failed: {exc}")
            with self._lock:
                if seq == self._request_seq:
                    self._result = (seq, kind, result)

        threading.Thread(target=run, daemon=True).start()

    def _new_session(self) -> None:
        self._cancel_pending()
        self.overlay_open = False
        self.session = chat_sessions.create_session(
            self.store, self.persona.get("id", "")
        )
        self.messages = []
        self.input_text = ""
        self.scroll_up = 0
        if self.api_key:
            self._start_request(
                "greeting",
                lambda: request_greeting(
                    self.api_key, self.persona, thinking=self.thinking
                ),
            )

    def _resume_session(self, session_id: str) -> None:
        if self.session is not None and session_id == self.session.get("id"):
            self.overlay_open = False
            return
        session = chat_sessions.set_active(self.store, session_id)
        if session is None:
            return
        self._cancel_pending()
        self.overlay_open = False
        self.session = session
        self.messages = []
        for msg in session.get("messages", []):
            if (
                msg.get("role") in ("user", "assistant")
                and isinstance(msg.get("content"), str)
                and msg.get("content")
            ):
                self._add_message(msg["role"], msg["content"], persist=False)
        self.input_text = ""
        self.scroll_up = 0
        if self.api_key and not self.messages:
            self._start_request(
                "greeting",
                lambda: request_greeting(
                    self.api_key, self.persona, thinking=self.thinking
                ),
            )

    def _submit(self) -> None:
        text = self.input_text.strip()
        if not text or self.busy or self.state == "unconfigured":
            return
        self.input_text = ""
        self.scroll_up = 0
        self._add_message("user", text)
        history = [
            {"role": m["role"], "content": m["content"]}
            for m in self.messages
            if m["role"] in ("user", "assistant")
        ]
        self._start_request(
            "chat",
            lambda: send_chat_request(
                self.api_key, self.persona, history, thinking=self.thinking
            ),
        )

    # --- scrolling ---
    def _view_height(self) -> int:
        return max(1, self.chat_bottom - self.chat_top)

    def _arrow_step(self) -> int:
        return max(30, int(self.line_h * 2))

    def _max_scroll(self) -> int:
        blocks = self._build_blocks()
        if not blocks:
            return 0
        total_h = sum(b[1] for b in blocks) + self.bubble_gap * (len(blocks) - 1)
        return max(0, total_h - self._view_height())

    def _scroll_by(self, delta: int) -> None:
        """Scroll the chat view by delta pixels (positive scrolls up)."""
        if self.state == "unconfigured":
            return
        limit = self._max_scroll()
        self.scroll_up = max(0, min(limit, self.scroll_up + int(delta)))

    # --- sessions overlay ---
    def _open_sessions(self) -> None:
        self.session_list_scroll = 0
        self._session_rows = []
        self.overlay_open = True

    def _scroll_sessions(self, delta: int) -> None:
        sessions = self.store.get("sessions", [])
        visible = max(1, self._session_visible_rows)
        max_scroll = max(0, len(sessions) - visible)
        self.session_list_scroll = max(
            0, min(max_scroll, self.session_list_scroll + int(delta))
        )

    def _handle_overlay_event(self, event) -> bool:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.overlay_open = False
                return False
            if event.key == pygame.K_UP:
                self._scroll_sessions(-1)
                return False
            if event.key == pygame.K_DOWN:
                self._scroll_sessions(1)
                return False
            if event.key == pygame.K_PAGEUP:
                self._scroll_sessions(-max(1, self._session_visible_rows - 1))
                return False
            if event.key == pygame.K_PAGEDOWN:
                self._scroll_sessions(max(1, self._session_visible_rows - 1))
                return False
            return False

        if event.type == getattr(pygame, "MOUSEWHEEL", -1):
            if getattr(event, "y", 0):
                self._scroll_sessions(-event.y)
            return False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, session_id in self._session_rows:
                if rect.collidepoint(event.pos):
                    self._resume_session(session_id)
                    return False
            if not self._overlay_panel.collidepoint(event.pos):
                self.overlay_open = False
            return False
        return False

    # --- saver loop interface ---
    def handle_event(self, event) -> bool:
        """Return True to exit the screensaver (Esc only)."""
        if self.overlay_open:
            return self._handle_overlay_event(event)

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return True
            if self.state == "unconfigured":
                return False
            if event.key == pygame.K_UP:
                self._scroll_by(self._arrow_step())
                return False
            if event.key == pygame.K_DOWN:
                self._scroll_by(-self._arrow_step())
                return False
            if event.key == pygame.K_PAGEUP:
                self._scroll_by(int(self._view_height() * 0.85))
                return False
            if event.key == pygame.K_PAGEDOWN:
                self._scroll_by(-int(self._view_height() * 0.85))
                return False
            if event.key == pygame.K_HOME:
                self._scroll_by(self._max_scroll())
                return False
            if event.key == pygame.K_END:
                self.scroll_up = 0
                return False
            if event.key == pygame.K_BACKSPACE:
                self.input_text = self.input_text[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._submit()
            elif event.unicode:
                ch = event.unicode
                if (
                    ch.isprintable()
                    and ch not in ("\n", "\r", "\t")
                    and len(self.input_text) < self.MAX_INPUT_LEN
                ):
                    self.input_text += ch
            return False

        if event.type == getattr(pygame, "MOUSEWHEEL", -1):
            if self.state != "unconfigured" and getattr(event, "y", 0):
                self._scroll_by(event.y * self._arrow_step())
            return False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.state != "unconfigured":
                if self.new_rect.collidepoint(event.pos):
                    self._new_session()
                    return False
                if self.sessions_rect.collidepoint(event.pos):
                    self._open_sessions()
                    return False
                if self.send_rect.collidepoint(event.pos):
                    self._submit()
        return False

    def update(self) -> None:
        self.time = time.monotonic() - self._started
        if self.state == "unconfigured":
            return
        with self._lock:
            item = self._result
            self._result = None
        if item is None:
            return
        seq, _kind, result = item
        if seq != self._request_seq:
            return
        self.busy = False
        if result.ok and result.reply.strip():
            self._add_message("assistant", result.reply.strip())
        else:
            message = result.message or "DeepSeek request failed."
            self._add_message("error", message)
            print(f"DeepSeek Chat: {message}", file=sys.stderr)

    # --- drawing ---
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

    def _draw_unconfigured(self, surface) -> None:
        radius = max(28, int(self.unit * 0.10))
        self._draw_sad_face(surface, self.width // 2, int(self.height * 0.34), radius)

        title = "DeepSeek is not configured."
        if self.title_font is not None:
            rendered = self.title_font.render(title, True, TEXT)
            rect = rendered.get_rect(
                midtop=(self.width // 2, int(self.height * 0.55))
            )
            surface.blit(rendered, rect)

        hint = "Run 'system-screensaver settings' to add your DeepSeek API key."
        if self.hint_big_font is not None:
            max_w = int(self.width * 0.82)
            lines = self._wrap(hint, self.hint_big_font, max_w)[:3]
            y = int(self.height * 0.68)
            line_h = int(self.hint_big_font.get_linesize() * 1.25)
            for line in lines:
                rendered = self.hint_big_font.render(line, True, DIM)
                rect = rendered.get_rect(midtop=(self.width // 2, y))
                surface.blit(rendered, rect)
                y += line_h

    def _draw_header_button(
        self, surface, rect: pygame.Rect, label: str, accent: bool = False
    ) -> None:
        radius = max(5, int(8 * self.scale))
        bg = (14, 34, 58) if accent else (18, 26, 48)
        border = ACCENT if accent else LINE
        fg = ACCENT if accent else TEXT
        pygame.draw.rect(surface, bg, rect, border_radius=radius)
        pygame.draw.rect(
            surface, border, rect, max(1, int(1 * self.scale)), border_radius=radius
        )
        if self.button_font is not None:
            rendered = self.button_font.render(label, True, fg)
            surface.blit(rendered, rendered.get_rect(center=rect.center))

    def _draw_header(self, surface) -> None:
        name = self.persona["name"].upper()
        if self.header_font is not None:
            rendered = self.header_font.render(name, True, ACCENT)
            surface.blit(rendered, (self.margin_x, self.header_top))
        self._draw_header_button(surface, self.new_rect, "NEW", accent=True)
        self._draw_header_button(surface, self.sessions_rect, "SESSIONS")
        if self.hint_font is not None and self.header_font is not None:
            hint = "↑/↓ or wheel: scroll   Enter: send   Esc: exit"
            rendered = self.hint_font.render(hint, True, DIM)
            name_w = self.header_font.size(name)[0]
            hint_x = (
                self.sessions_rect.x
                - max(10, int(14 * self.scale))
                - rendered.get_width()
            )
            if hint_x > self.margin_x + name_w + 12:
                y = self.header_top + (self.header_h - rendered.get_height()) // 2
                surface.blit(rendered, (hint_x, y))
        line_y = self.header_top + self.header_h + max(6, int(8 * self.scale))
        pygame.draw.rect(
            surface,
            LINE,
            pygame.Rect(
                self.margin_x,
                line_y,
                self.width - self.margin_x * 2,
                max(1, int(2 * self.scale)),
            ),
        )

    def _message_block(self, msg: dict) -> tuple[int, int, list[str], str]:
        lines = msg.get("_lines") or [""]
        font = self.msg_font
        text_w = 0
        if font is not None:
            text_w = max((font.size(line)[0] for line in lines), default=0)
        max_bubble_w = self.max_bubble_text_w + self.pad_x * 2
        bubble_w = min(max_bubble_w, text_w) + self.pad_x * 2
        bubble_h = len(lines) * self.line_h + self.pad_y * 2
        role = msg.get("role", "assistant")
        return bubble_w, bubble_h, lines, role

    def _build_blocks(self) -> list[tuple[int, int, list[str], str]]:
        blocks = [self._message_block(m) for m in self.messages]
        if self.busy:
            dots = "." * ((int(self.time * 2.2) % 3) + 1)
            typing = {"role": "typing", "content": dots}
            self._layout_message(typing)
            blocks.append(self._message_block(typing))
        return blocks

    def _draw_chat(self, surface) -> None:
        view_h = self._view_height()
        blocks = self._build_blocks()
        if not blocks:
            return

        gap = self.bubble_gap
        total_h = sum(b[1] for b in blocks) + gap * (len(blocks) - 1)
        max_offset = max(0, total_h - view_h)
        self.scroll_up = max(0, min(max_offset, self.scroll_up))
        offset = max_offset - self.scroll_up
        y = self.chat_top - offset

        chat_rect = pygame.Rect(0, self.chat_top, self.width, view_h)
        previous_clip = surface.get_clip()
        surface.set_clip(chat_rect)
        for bubble_w, bubble_h, lines, role in blocks:
            if y + bubble_h >= self.chat_top and y <= self.chat_bottom:
                if role == "user":
                    bg, border, fg = USER_BG, USER_BORDER, TEXT
                    x = self.width - self.margin_x - bubble_w
                elif role == "error":
                    bg, border, fg = ERROR_BG, ERROR_BORDER, ERROR_TEXT
                    x = self.margin_x
                elif role == "typing":
                    bg, border, fg = ASSIST_BG, ASSIST_BORDER, DIM
                    x = self.margin_x
                else:
                    bg, border, fg = ASSIST_BG, ASSIST_BORDER, TEXT
                    x = self.margin_x

                rect = pygame.Rect(int(x), int(y), int(bubble_w), int(bubble_h))
                pygame.draw.rect(surface, bg, rect, border_radius=self.bubble_radius)
                pygame.draw.rect(
                    surface,
                    border,
                    rect,
                    max(1, int(1 * self.scale)),
                    border_radius=self.bubble_radius,
                )
                if self.msg_font is not None:
                    text_y = rect.y + self.pad_y
                    for line in lines:
                        if line:
                            rendered = self.msg_font.render(line, True, fg)
                            surface.blit(
                                rendered, (rect.x + self.pad_x, text_y)
                            )
                        text_y += self.line_h
            y += bubble_h + gap

        if max_offset > 0:
            track_w = max(4, int(5 * self.scale))
            track_x = self.width - self.margin_x + max(4, int(8 * self.scale))
            track_rect = pygame.Rect(track_x, self.chat_top, track_w, view_h)
            pygame.draw.rect(surface, (20, 28, 49), track_rect, border_radius=track_w // 2)
            thumb_h = max(24, int(view_h * view_h / total_h))
            thumb_h = min(view_h, thumb_h)
            travel = max(1, view_h - thumb_h)
            thumb_y = self.chat_top + int((offset / max_offset) * travel)
            thumb_rect = pygame.Rect(track_x, thumb_y, track_w, thumb_h)
            pygame.draw.rect(surface, ACCENT, thumb_rect, border_radius=track_w // 2)
        surface.set_clip(previous_clip)

    def _draw_input(self, surface) -> None:
        radius = max(6, int(10 * self.scale))
        pygame.draw.rect(surface, INPUT_BG, self.input_rect, border_radius=radius)
        pygame.draw.rect(
            surface,
            ACCENT,
            self.input_rect,
            max(1, int(2 * self.scale)),
            border_radius=radius,
        )

        font = self.input_font
        if font is not None:
            inner = self.input_rect.inflate(-self.pad_x * 2, -self.pad_y * 2)
            previous_clip = surface.get_clip()
            surface.set_clip(self.input_rect.inflate(-2, -2))
            text_y = self.input_rect.centery - font.get_height() // 2

            if self.input_text:
                shown = self.input_text
                while shown and font.size(shown)[0] > inner.width - 4:
                    shown = shown[1:]
                color = TEXT
            else:
                shown = "Type a message..."
                color = DIM

            rendered = font.render(shown, True, color)
            text_x = inner.x
            surface.blit(rendered, (text_x, text_y))

            if int(self.time * 2) % 2 == 0:
                cursor_x = text_x + font.size(shown)[0] + 2
                pygame.draw.rect(
                    surface,
                    ACCENT,
                    pygame.Rect(
                        cursor_x,
                        text_y + 2,
                        max(2, int(2 * self.scale)),
                        max(4, font.get_height() - 4),
                    ),
                )
            surface.set_clip(previous_clip)

        can_send = (
            bool(self.input_text.strip())
            and not self.busy
            and self.state != "unconfigured"
        )
        if can_send:
            bg, fg = ACCENT, (4, 10, 20)
        else:
            bg, fg = (24, 34, 54), DIM
        pygame.draw.rect(surface, bg, self.send_rect, border_radius=radius)
        if self.button_font is not None:
            label = self.button_font.render("SEND", True, fg)
            rect = label.get_rect(center=self.send_rect.center)
            surface.blit(label, rect)

    def _draw_sessions_overlay(self, surface) -> None:
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill((2, 4, 10, 185))
        surface.blit(dim, (0, 0))

        margin_y = max(18, int(self.height * 0.08))
        panel = pygame.Rect(
            self.margin_x,
            margin_y,
            self.width - self.margin_x * 2,
            self.height - margin_y * 2,
        )
        self._overlay_panel = panel
        radius = max(8, int(14 * self.scale))
        pygame.draw.rect(surface, (12, 18, 36), panel, border_radius=radius)
        pygame.draw.rect(
            surface, LINE, panel, max(1, int(2 * self.scale)), border_radius=radius
        )

        title_h = 24
        if self.header_font is not None:
            rendered = self.header_font.render("CHAT SESSIONS", True, ACCENT)
            title_h = rendered.get_height()
            surface.blit(
                rendered,
                (panel.x + self.pad_x * 2, panel.y + max(10, int(12 * self.scale))),
            )

        footer_h = 14
        if self.hint_font is not None:
            footer = "Click: resume   ↑/↓ or wheel: scroll   Esc: close"
            rendered = self.hint_font.render(footer, True, DIM)
            footer_h = rendered.get_height() + max(10, int(12 * self.scale))
            surface.blit(
                rendered,
                (
                    panel.x + self.pad_x * 2,
                    panel.bottom - footer_h + max(2, int(4 * self.scale)),
                ),
            )

        list_top = panel.y + max(10, int(12 * self.scale)) + title_h + max(
            16, int(22 * self.scale)
        )
        list_bottom = panel.bottom - max(footer_h, 20) - max(4, int(6 * self.scale))
        row_h = max(40, int(self.unit * 0.098))
        visible = max(1, (list_bottom - list_top) // row_h)
        self._session_visible_rows = visible

        sessions = self.store.get("sessions", [])
        max_scroll = max(0, len(sessions) - visible)
        self.session_list_scroll = max(0, min(max_scroll, self.session_list_scroll))
        self._session_rows = []
        if not sessions:
            if self.msg_font is not None:
                rendered = self.msg_font.render("No saved sessions yet.", True, DIM)
                surface.blit(rendered, rendered.get_rect(center=panel.center))
            return

        row_radius = max(5, int(8 * self.scale))
        shown = min(visible, max(0, len(sessions) - self.session_list_scroll))
        for i in range(shown):
            session = sessions[self.session_list_scroll + i]
            row_rect = pygame.Rect(
                panel.x + self.pad_x,
                list_top + i * row_h,
                panel.width - self.pad_x * 2,
                row_h - max(4, int(5 * self.scale)),
            )
            active = session.get("id") == self.session.get("id")
            row_bg = (20, 42, 68) if active else (20, 27, 50)
            row_border = ACCENT if active else LINE
            pygame.draw.rect(surface, row_bg, row_rect, border_radius=row_radius)
            pygame.draw.rect(
                surface,
                row_border,
                row_rect,
                max(1, int(1 * self.scale)),
                border_radius=row_radius,
            )

            title = chat_sessions.session_title(session)
            if self.msg_font is not None:
                max_text_w = row_rect.width - self.pad_x * 2 - (60 if active else 0)
                while len(title) > 4 and self.msg_font.size(title)[0] > max_text_w:
                    title = title[:-4].rstrip() + "..."
                rendered = self.msg_font.render(title, True, TEXT)
                surface.blit(
                    rendered,
                    (row_rect.x + self.pad_x, row_rect.y + max(4, int(5 * self.scale))),
                )
            if active and self.hint_font is not None:
                tag = self.hint_font.render("ACTIVE", True, ACCENT)
                surface.blit(
                    tag,
                    (
                        row_rect.right - self.pad_x - tag.get_width(),
                        row_rect.y + max(5, int(7 * self.scale)),
                    ),
                )
            if self.hint_font is not None:
                updated = datetime.fromtimestamp(
                    session.get("updated", time.time())
                ).strftime("%Y-%m-%d %H:%M")
                count = len(session.get("messages", []))
                meta = f"{updated} · {count} message" + ("" if count == 1 else "s")
                rendered = self.hint_font.render(meta, True, DIM)
                surface.blit(
                    rendered,
                    (
                        row_rect.x + self.pad_x,
                        row_rect.bottom - rendered.get_height() - max(3, int(4 * self.scale)),
                    ),
                )
            self._session_rows.append((row_rect, session["id"]))

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))
        if self.state == "unconfigured":
            self._draw_unconfigured(surface)
            return
        self._draw_header(surface)
        self._draw_chat(surface)
        self._draw_input(surface)
        if self.overlay_open:
            self._draw_sessions_overlay(surface)
