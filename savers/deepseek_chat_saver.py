#!/usr/bin/env python3
"""Interactive DeepSeek Chat screensaver.

Opens in the active persisted chat session (or greets in a fresh one), allows
multi-turn chat in the selected persona, and supports resuming saved sessions.
Only Esc exits (or closes the sessions overlay).
"""

from __future__ import annotations

import json
import math
import sys
import threading
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import pygame

import chat_sessions
import config as appconfig
import ui_theme
from idle_settings import ChatbotIdleSettings
from deepseek_chat import (
    GREETING_PROMPT,
    GreetingResult,
    get_persona,
    request_greeting,
    stream_chat_request,
)
from deepseek_models import (
    compute_cost,
    estimate_usage,
    format_tokens,
    get_model,
    normalize_usage,
)
from groq_chat import (
    DEFAULT_GROQ_MODEL,
    get_groq_model,
    request_greeting as request_groq_greeting,
    stream_chat_request as stream_groq_chat_request,
)
from meta_images import (
    DEFAULT_META_MODEL,
    generate_meta_image,
    meta_model_name,
)
from adventure_presets import split_illustrated_reply
from overlay import draw_indicator_line, is_deepseek_peak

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
GOLD = (255, 214, 110)
BG_TOP = (10, 16, 34)
BG_BOTTOM = (3, 5, 14)
BTN_BG = (18, 26, 48)
BTN_ACCENT_BG = (14, 34, 58)
CHIP_BG = (14, 22, 44)
CHIP_BORDER = (40, 56, 92)
SCROLL_TRACK = (20, 28, 49)
BTN_DISABLED_BG = (24, 34, 54)
ACCENT_FG = (4, 10, 20)
PANEL_BG = (12, 18, 36)
ROW_BG = (20, 27, 50)
ROW_SELECTED = (20, 42, 68)
OVERLAY_DIM = (2, 4, 10, 190)
PEAK_COLOR = (255, 70, 70)


def apply_theme(theme_id: str) -> None:
    global ACCENT, TEXT, DIM, LINE, INPUT_BG, USER_BG, USER_BORDER
    global ASSIST_BG, ASSIST_BORDER, ERROR_BG, ERROR_BORDER, ERROR_TEXT, GOLD
    global BG_TOP, BG_BOTTOM, BTN_BG, BTN_ACCENT_BG, CHIP_BG, CHIP_BORDER
    global SCROLL_TRACK, BTN_DISABLED_BG, ACCENT_FG, PANEL_BG, ROW_BG
    global ROW_SELECTED, OVERLAY_DIM, PEAK_COLOR
    theme = ui_theme.get_theme(theme_id)
    ACCENT = theme["accent"]
    TEXT = theme["text"]
    DIM = theme["dim"]
    LINE = theme["line"]
    INPUT_BG = theme["input_bg"]
    USER_BG = theme["user_bg"]
    USER_BORDER = theme["user_border"]
    ASSIST_BG = theme["assist_bg"]
    ASSIST_BORDER = theme["assist_border"]
    ERROR_BG = theme["error_bg"]
    ERROR_BORDER = theme["error_border"]
    ERROR_TEXT = theme["error_text"]
    GOLD = theme["gold"]
    BG_TOP = theme["bg_top"]
    BG_BOTTOM = theme["bg_bottom"]
    BTN_BG = theme["button_bg"]
    BTN_ACCENT_BG = theme["button_accent_bg"]
    CHIP_BG = theme["chip_bg"]
    CHIP_BORDER = theme["chip_border"]
    SCROLL_TRACK = theme["scroll_track"]
    BTN_DISABLED_BG = theme["button_disabled_bg"]
    ACCENT_FG = theme["accent_fg"]
    PANEL_BG = theme["panel_bg"]
    ROW_BG = theme["row_bg"]
    ROW_SELECTED = theme["row_selected"]
    OVERLAY_DIM = theme["overlay_dim"]
    PEAK_COLOR = theme["peak_color"]


class DeepSeekChat:
    """Multi-turn chat with the DeepSeek persona bot."""

    interactive = True
    show_cursor = True
    MAX_INPUT_LEN = 300
    MIN_WPM_CHARS = 10
    PAUSE_SECONDS = 2.0
    SESSIONS_PATH = appconfig.DEEPSEEK_CHAT_SESSIONS_PATH
    GROQ_SESSIONS_PATH = appconfig.GROQ_CHAT_SESSIONS_PATH
    handles_own_overlay = True
    supports_idle_effect = True

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        cfg = appconfig.load_config()
        self.cfg = cfg
        self.provider = cfg.get("chat_provider", "deepseek")
        if self.provider not in ("deepseek", "groq"):
            self.provider = "deepseek"
        self.provider_name = "Groq" if self.provider == "groq" else "DeepSeek"
        self.sessions_path = (
            self.GROQ_SESSIONS_PATH
            if self.provider == "groq"
            else self.SESSIONS_PATH
        )
        self.persona = self._load_identity(cfg)
        if self.provider == "groq":
            self.api_key = cfg.get("groq_api_key", "")
            self.model = cfg.get("groq_model", DEFAULT_GROQ_MODEL)
        else:
            self.api_key = cfg.get("deepseek_api_key", "")
            self.model = "deepseek-flash"
        self.thinking = cfg.get("deepseek_thinking", "off")
        self.meta_api_key = cfg.get("meta_api_key", "")
        self.meta_model = cfg.get("meta_model", DEFAULT_META_MODEL)
        self.holidays = set(cfg.get("deepseek_holidays", []))
        self.theme_id = ui_theme.normalize_theme(cfg.get("deepseek_theme"))
        apply_theme(self.theme_id)
        self._idle_settings = ChatbotIdleSettings(self)
        self.show_dot = bool(cfg.get("deepseek_dot", False))
        clock_mode = cfg.get("deepseek_clock", "off")
        self.clock_mode = clock_mode if clock_mode in ("off", "24h", "12h") else "off"
        self.dot_radius = max(1, int(cfg.get("deepseek_dot_size", 4)))
        self._request_system_prompt = self.persona.get("prompt", "")
        self._request_history: list[dict] = []
        self._request_off_peak = False

        self._started = time.monotonic()
        self.time = 0.0
        self._result = None
        self._lock = threading.Lock()
        self._image_results: list[tuple[dict, object]] = []
        self._image_lock = threading.Lock()
        self._image_cache: dict[tuple, object] = {}
        self._image_hotspots: list[tuple[pygame.Rect, str]] = []
        self._viewer_image: str | None = None
        self._illustrated_confirmed = False
        self._request_seq = 0
        self._stream_buffer = ""
        self._stream_msg: dict | None = None
        self._stream_text = ""
        self._stream_session_msg: dict | None = None
        self._last_stream_save = 0.0
        self.busy = False
        self.state = "unconfigured" if not self.api_key else "chat"

        self._fonts: dict[tuple[int, bool, bool, bool], object] = {}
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
        self.stat_font = self._font(max(11, int(self.unit * 0.030)), bold=True)
        self.token_font = self._font(max(9, int(self.unit * 0.023)), mono=True)

        self.line_h = int(
            (self.msg_font.get_linesize() if self.msg_font else 20) * 1.18
        )
        # Bubbles can use the full chat area (about 90% of screen width,
        # leaving the 5% side margins on both sides).
        self.max_bubble_text_w = max(
            120, self.width - margin_x * 2 - self.pad_x * 2
        )

        top = max(12, int(self.height * 0.04))
        self.header_top = top
        header_h = self.header_font.get_height() if self.header_font else 24
        self.header_h = header_h
        self.chip_gap = max(6, int(8 * self.scale))
        self.chip_h = max(22, int(self.unit * 0.052))
        self.chips_top = top + header_h + self.chip_gap
        self.usage_top = self.chips_top + self.chip_h + max(4, int(6 * self.scale))
        self.usage_h = (
            self.token_font.get_height() if self.token_font else 12
        )
        line_y = self.usage_top + self.usage_h + max(6, int(8 * self.scale))
        self.header_line_y = line_y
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
        self.button_y = button_y
        self.button_h = button_h
        self.theme_rect = pygame.Rect(0, 0, 0, 0)
        self._layout_theme_button()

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
        self.input_placeholder = "Type a message..."
        self.scroll_offset = 0.0  # viewport top in chat-content pixels
        self._scroll_anchor_msg: dict | None = None
        self._anchor_screen_y = 0.0
        self._min_scroll_max = 0.0

        # Typing WPM tracking for chat messages (separate from Typing Test).
        self.daily_best = 0.0
        self.all_time_best = 0.0
        self.all_time_date = ""
        self._today = date.today().isoformat()
        self._typing_elapsed = 0.0
        self._typing_last_ts: float | None = None
        self._typing_active = False
        self._load_stats()

        self.overlay_open = False
        self.session_list_scroll = 0
        self._session_rows: list[tuple[pygame.Rect, str]] = []
        self._overlay_panel = pygame.Rect(0, 0, 0, 0)
        self._session_visible_rows = 5

        # Load the persistent active session (or create one).
        self.store = chat_sessions.load_store(self.sessions_path)
        active = None
        active_id = self.store.get("active_id")
        if active_id:
            for candidate in self.store.get("sessions", []):
                if candidate.get("id") == active_id:
                    active = candidate
                    break
        if active is None:
            active = chat_sessions.create_session(
                self.store, self.persona.get("id", ""), path=self.sessions_path
            )
        self.session = active
        self._sync_identity_from_session(active)
        for msg in self.session.get("messages", []):
            if (
                msg.get("role") in ("user", "assistant")
                and isinstance(msg.get("content"), str)
                and msg.get("content")
            ):
                loaded_error = msg.get("image_error", "")
                if (
                    msg.get("image_prompt")
                    and not msg.get("image_file")
                    and not loaded_error
                ):
                    loaded_error = "Illustration was not generated."
                ui_msg = self._add_message(
                    msg["role"],
                    msg["content"],
                    persist=False,
                    hidden=bool(msg.get("hidden")),
                    image_prompt=msg.get("image_prompt", ""),
                    image_file=msg.get("image_file", ""),
                    image_error=loaded_error,
                )
                ui_msg["_session_entry"] = msg
                ui_msg["_session_ref"] = self.session
        self.scroll_offset = float(self._max_scroll())

        if self.api_key and not self.messages:
            self._start_initial_turn()

    # --- identity / initial turn hooks (overridden by adventure mode) ---
    def _load_identity(self, cfg: dict) -> dict:
        return get_persona(cfg.get("deepseek_persona", "neutral"))

    def _sync_identity_from_session(self, session: dict) -> None:
        pass

    def _request_greeting(self) -> GreetingResult:
        if self.provider == "groq":
            return request_groq_greeting(
                self.api_key,
                self.persona,
                thinking=self.thinking,
                model=self.model,
            )
        return request_greeting(
            self.api_key, self.persona, thinking=self.thinking
        )

    def _start_initial_turn(self) -> None:
        self._start_request("greeting", self._request_greeting)

    def _is_illustrated_mode(self) -> bool:
        return bool(self.persona.get("image_per_turn", False))

    def _before_submit(self) -> bool:
        return True

    def _stream_visible_content(self, raw: str) -> str:
        if self._is_illustrated_mode():
            visible, _prompt = split_illustrated_reply(raw, streaming=True)
            return visible
        return raw

    def _sync_message_entry(self, msg: dict) -> None:
        """Persist current image fields onto the message's session entry."""
        entry = msg.get("_session_entry")
        session = msg.get("_session_ref") or self.session
        if entry is not None:
            entry["content"] = msg.get("content", "")
            for key in ("image_prompt", "image_file", "image_error"):
                value = msg.get(key)
                if isinstance(value, str) and value:
                    entry[key] = value
                else:
                    entry.pop(key, None)
        if session is not None:
            session["updated"] = time.time()
        chat_sessions.save_store(self.store, self.sessions_path)

    def _apply_image_results(self) -> None:
        with self._image_lock:
            items = self._image_results
            self._image_results = []
        for msg, result in items:
            msg.pop("image_pending", None)
            if result.ok and result.image_path is not None:
                msg["image_file"] = Path(result.image_path).name
                msg.pop("image_error", None)
            else:
                msg["image_error"] = result.message or "Image generation failed."
            self._sync_message_entry(msg)

    def _start_adventure_image(self, msg: dict, prompt: str) -> None:
        if not self.meta_api_key:
            msg["image_error"] = (
                "Meta API key is not configured. Run 'system-screensaver settings' "
                "→ Meta to add it."
            )
            self._sync_message_entry(msg)
            return
        msg["image_pending"] = True
        self._sync_message_entry(msg)
        appconfig.ensure_state_dir()
        output_dir = appconfig.ADVENTURE_IMAGES_DIR
        output_dir.mkdir(parents=True, exist_ok=True)
        filename = (
            f"adventure-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}.jpg"
        )
        output_path = output_dir / filename
        api_key = self.meta_api_key
        model = self.meta_model

        def worker() -> None:
            try:
                result = generate_meta_image(api_key, model, prompt, output_path)
            except Exception as exc:  # noqa: BLE001 - network/image errors vary
                from meta_images import ImageGenerationResult

                result = ImageGenerationResult(False, f"Meta request failed: {exc}")
            with self._image_lock:
                self._image_results.append((msg, result))

        threading.Thread(target=worker, daemon=True).start()

    def _image_side(self) -> int:
        view_h = max(80, self.chat_bottom - self.chat_top)
        return max(120, min(256, int(self.width * 0.32), view_h - 20))

    def _message_has_image_block(self, msg: dict) -> bool:
        return bool(
            msg.get("image_prompt")
            or msg.get("image_file")
            or msg.get("image_error")
            or msg.get("image_pending")
        )

    def _layout_theme_button(self) -> None:
        pad = max(7, int(9 * self.scale))
        gap = max(6, int(8 * self.scale))
        label = f"THEME: {ui_theme.theme_label(self.theme_id).upper()}"
        width = max(
            64,
            (self.button_font.size(label)[0] if self.button_font else 80)
            + pad * 2,
        )
        self.theme_rect = pygame.Rect(
            self.sessions_rect.x - gap - width,
            self.button_y,
            width,
            self.button_h,
        )
        idle_label = "IDLE"
        idle_w = max(
            44,
            (self.button_font.size(idle_label)[0] if self.button_font else 34)
            + pad * 2,
        )
        self.idle_rect = pygame.Rect(
            self.theme_rect.x - gap - idle_w,
            self.button_y,
            idle_w,
            self.button_h,
        )

    def _relayout_extra_buttons(self) -> None:
        pass

    def _leftmost_header_button_x(self) -> int:
        return self.idle_rect.x

    def _cycle_theme(self) -> None:
        ids = list(ui_theme.THEME_IDS)
        if self.theme_id in ids:
            index = (ids.index(self.theme_id) + 1) % len(ids)
        else:
            index = 0
        self.theme_id = ids[index]
        apply_theme(self.theme_id)
        cfg = appconfig.load_config()
        cfg["deepseek_theme"] = self.theme_id
        appconfig.save_config(cfg)
        self.bg = self._build_background()
        self._layout_theme_button()
        self._relayout_extra_buttons()

    # --- typing stats ---
    @staticmethod
    def _as_float(value) -> float:
        try:
            result = float(value)
        except (TypeError, ValueError):
            return 0.0
        if result != result or result < 0:
            return 0.0
        return result

    def _load_stats(self) -> None:
        try:
            raw = json.loads(
                appconfig.DEEPSEEK_CHAT_STATS_PATH.read_text(encoding="utf-8")
            )
        except (OSError, ValueError, json.JSONDecodeError):
            return
        if not isinstance(raw, dict):
            return
        daily = raw.get("daily")
        if isinstance(daily, dict) and daily.get("date") == self._today:
            self.daily_best = self._as_float(daily.get("wpm"))
        all_time = raw.get("all_time")
        if isinstance(all_time, dict):
            self.all_time_best = self._as_float(all_time.get("wpm"))
            all_time_date = all_time.get("date")
            if isinstance(all_time_date, str):
                self.all_time_date = all_time_date

    def _save_stats(self) -> None:
        payload = {
            "daily": {
                "date": self._today,
                "wpm": round(self.daily_best, 2),
            },
            "all_time": {
                "wpm": round(self.all_time_best, 2),
                "date": self.all_time_date,
            },
        }
        try:
            appconfig.ensure_state_dir()
            tmp = appconfig.DEEPSEEK_CHAT_STATS_PATH.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            tmp.replace(appconfig.DEEPSEEK_CHAT_STATS_PATH)
        except OSError:
            pass

    def _refresh_day(self) -> None:
        today = date.today().isoformat()
        if today != self._today:
            self._today = today
            self.daily_best = 0.0

    def _reset_typing_timer(self) -> None:
        self._typing_elapsed = 0.0
        self._typing_last_ts = None
        self._typing_active = False

    def _record_typing_activity(self, now: float) -> None:
        if self._typing_last_ts is None:
            self._typing_elapsed = 0.0
            self._typing_last_ts = now
            self._typing_active = True
            return
        delta = now - self._typing_last_ts
        if delta > 0.0:
            # Stop counting time once the user has been idle for 2 seconds.
            self._typing_elapsed += min(delta, self.PAUSE_SECONDS)
        self._typing_last_ts = now
        self._typing_active = True

    def _live_wpm(self) -> float | None:
        if not self._typing_active or self._typing_last_ts is None:
            return None
        chars = len(self.input_text.strip())
        if chars < 1:
            return None
        elapsed = self._typing_elapsed
        gap = time.monotonic() - self._typing_last_ts
        if gap > 0.0:
            elapsed += min(gap, self.PAUSE_SECONDS)
        if elapsed <= 0.05:
            return None
        return (chars / 5.0) / (elapsed / 60.0)

    def _compute_message_wpm(self, text: str, now: float) -> float | None:
        if not self._typing_active or self._typing_last_ts is None:
            return None
        if len(text) < self.MIN_WPM_CHARS:
            return None
        elapsed = self._typing_elapsed
        gap = now - self._typing_last_ts
        if gap > 0.0:
            elapsed += min(gap, self.PAUSE_SECONDS)
        if elapsed <= 0.05:
            return None
        return (len(text) / 5.0) / (elapsed / 60.0)

    def _record_wpm(self, wpm: float | None) -> None:
        if wpm is None:
            return
        self._refresh_day()
        changed = False
        if wpm > self.daily_best:
            self.daily_best = wpm
            changed = True
        if wpm > self.all_time_best:
            self.all_time_best = wpm
            self.all_time_date = self._today
            changed = True
        if changed:
            self._save_stats()

    # --- setup / request ---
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

    def _font(
        self, size: int, bold: bool = False, serif: bool = False, mono: bool = False
    ):
        key = (size, bold, serif, mono)
        font = self._fonts.get(key)
        if font is None:
            if mono:
                families = "dejavusansmono,liberationmono,monospace"
            elif serif:
                families = "dejavuserif,georgia,timesnewroman"
            else:
                families = "dejavusans,arial,helvetica"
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

    def _add_message(
        self,
        role: str,
        content: str,
        persist: bool = True,
        hidden: bool = False,
        image_prompt: str = "",
        image_file: str = "",
        image_error: str = "",
    ) -> dict:
        msg = {"role": role, "content": content}
        if hidden:
            msg["hidden"] = True
        if image_prompt:
            msg["image_prompt"] = image_prompt
        if image_file:
            msg["image_file"] = image_file
        if image_error:
            msg["image_error"] = image_error
        self._layout_message(msg)
        self.messages.append(msg)
        if persist and role in ("user", "assistant") and self.session is not None:
            entry_msg = {"role": role, "content": content}
            if hidden:
                entry_msg["hidden"] = True
            if image_prompt:
                entry_msg["image_prompt"] = image_prompt
            if image_file:
                entry_msg["image_file"] = image_file
            if image_error:
                entry_msg["image_error"] = image_error
            self.session.setdefault("messages", []).append(entry_msg)
            self.session["updated"] = time.time()
            msg["_session_entry"] = entry_msg
            msg["_session_ref"] = self.session
            chat_sessions.save_store(self.store, self.sessions_path)
        return msg

    def _reset_stream_state(self) -> None:
        with self._lock:
            self._stream_buffer = ""
        self._stream_msg = None
        self._stream_text = ""
        self._stream_session_msg = None
        self._last_stream_save = 0.0

    def _persist_stream_partial(
        self, text: str, image_prompt: str | None = None
    ) -> None:
        content = text.strip()
        if (not content and not image_prompt) or self.session is None:
            return
        if self._stream_session_msg is not None:
            self._stream_session_msg["content"] = content
            entry = self._stream_session_msg
        else:
            entry = {"role": "assistant", "content": content}
            self.session.setdefault("messages", []).append(entry)
            self._stream_session_msg = entry
        if image_prompt is not None:
            if image_prompt:
                entry["image_prompt"] = image_prompt
            else:
                entry.pop("image_prompt", None)
        if self._stream_msg is not None:
            self._stream_msg["_session_entry"] = entry
            self._stream_msg["_session_ref"] = self.session
        self.session["updated"] = time.time()
        chat_sessions.save_store(self.store, self.sessions_path)

    def _flush_stream_partial(self) -> None:
        with self._lock:
            buffered = self._stream_buffer
        raw = buffered or self._stream_text
        text = self._stream_visible_content(raw).strip()
        if text:
            self._persist_stream_partial(text)

    def _cancel_pending(self) -> None:
        self._flush_stream_partial()
        with self._lock:
            self._request_seq += 1
            self._result = None
            self._stream_buffer = ""
        self._stream_msg = None
        self._stream_text = ""
        self._stream_session_msg = None
        self._last_stream_save = 0.0
        self.busy = False

    def _start_request(self, kind: str, fn) -> None:
        self._request_system_prompt = self.persona.get("prompt", "")
        self._request_history = [
            {"role": "user", "content": GREETING_PROMPT}
        ] if kind == "greeting" else []
        self._request_off_peak = (
            False
            if self.provider == "groq"
            else not is_deepseek_peak(
                datetime.now(timezone.utc), self.holidays
            )
        )
        with self._lock:
            self._request_seq += 1
            seq = self._request_seq
            self._result = None
            self._stream_buffer = ""
        self._stream_msg = None
        self._stream_text = ""
        self._stream_session_msg = None
        self._last_stream_save = 0.0
        self.busy = True

        def run() -> None:
            try:
                result = fn()
            except Exception as exc:  # noqa: BLE001 - network errors vary
                result = GreetingResult(
                    False, f"{self.provider_name} request failed: {exc}"
                )
            with self._lock:
                if seq == self._request_seq:
                    self._result = (seq, kind, result)

        threading.Thread(target=run, daemon=True).start()

    def _on_stream_delta(self, seq: int, chunk: str) -> None:
        if not chunk:
            return
        with self._lock:
            if seq == self._request_seq:
                self._stream_buffer += chunk

    def _is_cancelled(self, seq: int) -> bool:
        with self._lock:
            return seq != self._request_seq

    def _start_stream_request(self, history: list[dict]) -> None:
        self._request_system_prompt = self.persona.get("prompt", "")
        self._request_history = [dict(turn) for turn in history]
        self._request_off_peak = (
            False
            if self.provider == "groq"
            else not is_deepseek_peak(
                datetime.now(timezone.utc), self.holidays
            )
        )
        with self._lock:
            self._request_seq += 1
            seq = self._request_seq
            self._result = None
            self._stream_buffer = ""
        self._stream_msg = None
        self._stream_text = ""
        self._stream_session_msg = None
        self._last_stream_save = 0.0
        self.busy = True

        def run() -> None:
            try:
                if self.provider == "groq":
                    result = stream_groq_chat_request(
                        self.api_key,
                        self.persona,
                        history,
                        on_delta=lambda chunk: self._on_stream_delta(seq, chunk),
                        thinking=self.thinking,
                        model=self.model,
                        cancel_check=lambda: self._is_cancelled(seq),
                    )
                else:
                    result = stream_chat_request(
                        self.api_key,
                        self.persona,
                        history,
                        on_delta=lambda chunk: self._on_stream_delta(seq, chunk),
                        thinking=self.thinking,
                        cancel_check=lambda: self._is_cancelled(seq),
                    )
            except Exception as exc:  # noqa: BLE001 - network errors vary
                result = GreetingResult(
                    False, f"{self.provider_name} request failed: {exc}"
                )
            with self._lock:
                if seq == self._request_seq:
                    self._result = (seq, "chat_stream", result)

        threading.Thread(target=run, daemon=True).start()

    def _apply_stream_buffer(self, buffer: str) -> None:
        self._stream_text = buffer
        display = self._stream_visible_content(buffer)
        if not display:
            return
        if self._stream_msg is None:
            msg = {"role": "assistant", "content": display, "_streaming": True}
            self._layout_message(msg)
            self.messages.append(msg)
            self._stream_msg = msg
        elif self._stream_msg.get("content") != display:
            self._stream_msg["content"] = display
            self._layout_message(self._stream_msg)
        now = time.monotonic()
        if display.strip() and now - self._last_stream_save >= 0.5:
            self._persist_stream_partial(display)
            self._last_stream_save = now

    def _record_usage(self, result: GreetingResult, reply_text: str) -> None:
        if result.usage is None and not result.ok:
            return
        usage = result.usage
        if not isinstance(usage, dict):
            usage = estimate_usage(
                self._request_system_prompt, self._request_history, reply_text
            )
        tokens = normalize_usage(usage)
        if self.provider == "groq":
            cost = 0.0
        else:
            cost = compute_cost("deepseek-flash", usage, self._request_off_peak)
        if self.session is not None:
            totals = self.session.setdefault(
                "usage",
                {"input": 0, "output": 0, "cache_read": 0, "total": 0},
            )
            for key in ("input", "output", "cache_read", "total"):
                try:
                    totals[key] = max(0, int(totals.get(key, 0) or 0)) + tokens[key]
                except (KeyError, TypeError, ValueError):
                    pass
            try:
                self.session["cost"] = max(
                    0.0, float(self.session.get("cost", 0.0) or 0.0)
                ) + cost
            except (TypeError, ValueError):
                self.session["cost"] = cost
            self.session["context_tokens"] = tokens["total"]
            self.session["updated"] = time.time()
            chat_sessions.save_store(self.store, self.sessions_path)

    def _finish_stream(self, result: GreetingResult) -> None:
        result_text = (result.reply or "").strip()
        streamed_raw = self._stream_text.strip()
        final_raw = result_text or streamed_raw
        if result.ok and final_raw:
            if self._is_illustrated_mode():
                display_text, image_prompt = split_illustrated_reply(final_raw)
            else:
                display_text, image_prompt = final_raw, ""
            if self._stream_msg is None:
                msg = self._add_message(
                    "assistant",
                    display_text,
                    image_prompt=image_prompt,
                )
            else:
                self._stream_msg["content"] = display_text
                self._stream_msg.pop("_streaming", None)
                if image_prompt:
                    self._stream_msg["image_prompt"] = image_prompt
                self._layout_message(self._stream_msg)
                self._persist_stream_partial(
                    display_text,
                    image_prompt=image_prompt if image_prompt else None,
                )
                msg = self._stream_msg
            self._record_usage(result, final_raw)
            if self._is_illustrated_mode() and image_prompt:
                self._start_adventure_image(msg, image_prompt)
        else:
            message = (
                result.message
                or f"{self.provider_name} response did not contain reply text"
            )
            if streamed_raw:
                if self._is_illustrated_mode():
                    display_streamed = split_illustrated_reply(
                        streamed_raw, streaming=True
                    )[0].strip()
                else:
                    display_streamed = streamed_raw
                if display_streamed:
                    if self._stream_msg is not None:
                        self._stream_msg["content"] = display_streamed
                        self._stream_msg.pop("_streaming", None)
                        self._layout_message(self._stream_msg)
                        self._persist_stream_partial(display_streamed)
                    else:
                        self._add_message("assistant", display_streamed)
                elif self._stream_msg is not None:
                    try:
                        self.messages.remove(self._stream_msg)
                    except ValueError:
                        pass
            elif self._stream_msg is not None:
                try:
                    self.messages.remove(self._stream_msg)
                except ValueError:
                    pass
            self._add_message("error", message)
            if result.usage is not None:
                self._record_usage(result, streamed_raw)
            print(f"{self.provider_name} Chat: {message}", file=sys.stderr)
        self._reset_stream_state()

    def _new_session(self) -> None:
        self._cancel_pending()
        self.overlay_open = False
        self._illustrated_confirmed = False
        self.session = chat_sessions.create_session(
            self.store, self.persona.get("id", ""), path=self.sessions_path
        )
        self.messages = []
        self.input_text = ""
        self._reset_typing_timer()
        self._reset_scroll(False)
        if self.api_key:
            self._start_initial_turn()

    def _resume_session(self, session_id: str) -> None:
        if self.session is not None and session_id == self.session.get("id"):
            self.overlay_open = False
            return
        session = chat_sessions.set_active(
            self.store, session_id, path=self.sessions_path
        )
        if session is None:
            return
        self._cancel_pending()
        self.overlay_open = False
        self._illustrated_confirmed = False
        self.session = session
        self._sync_identity_from_session(session)
        self.messages = []
        for msg in session.get("messages", []):
            if (
                msg.get("role") in ("user", "assistant")
                and isinstance(msg.get("content"), str)
                and msg.get("content")
            ):
                loaded_error = msg.get("image_error", "")
                if (
                    msg.get("image_prompt")
                    and not msg.get("image_file")
                    and not loaded_error
                ):
                    loaded_error = "Illustration was not generated."
                ui_msg = self._add_message(
                    msg["role"],
                    msg["content"],
                    persist=False,
                    hidden=bool(msg.get("hidden")),
                    image_prompt=msg.get("image_prompt", ""),
                    image_file=msg.get("image_file", ""),
                    image_error=loaded_error,
                )
                ui_msg["_session_entry"] = msg
                ui_msg["_session_ref"] = self.session
        self.input_text = ""
        self._reset_typing_timer()
        self._reset_scroll(True)
        if self.api_key and not self.messages:
            self._start_initial_turn()

    def _submit(self) -> None:
        text = self.input_text.strip()
        if not text or self.busy or self.state == "unconfigured":
            return
        if not self._before_submit():
            return
        now = time.monotonic()
        wpm = self._compute_message_wpm(text, now)
        self._reset_typing_timer()
        self.input_text = ""
        user_msg = self._add_message("user", text)
        self._anchor_to_message_top(user_msg)
        self._record_wpm(wpm)
        history = []
        for m in self.messages:
            if m["role"] not in ("user", "assistant"):
                continue
            content = m["content"]
            if m["role"] == "assistant" and m.get("image_prompt"):
                content += (
                    "\n<scene_image>"
                    + str(m["image_prompt"])
                    + "</scene_image>"
                )
            history.append({"role": m["role"], "content": content})
        self._start_stream_request(history)

    # --- scrolling ---
    def _view_height(self) -> int:
        return max(1, self.chat_bottom - self.chat_top)

    def _arrow_step(self) -> int:
        return max(30, int(self.line_h * 2))

    def _content_height(self, blocks: list[dict] | None = None) -> int:
        if blocks is None:
            blocks = self._build_blocks()
        if not blocks:
            return 0
        return sum(b["h"] for b in blocks) + self.bubble_gap * (len(blocks) - 1)

    def _max_scroll(self) -> int:
        blocks = self._build_blocks()
        return max(0, self._content_height(blocks) - self._view_height())

    def _message_y(self, blocks: list[dict], msg: dict) -> float | None:
        y = 0.0
        for block in blocks:
            if block["msg"] is msg:
                return y
            y += block["h"] + self.bubble_gap
        return None

    def _resolve_scroll_offset(self, blocks: list[dict] | None = None) -> float:
        if blocks is None:
            blocks = self._build_blocks()
        if self._scroll_anchor_msg is not None:
            anchor_y = self._message_y(blocks, self._scroll_anchor_msg)
            if anchor_y is not None:
                return max(0.0, anchor_y - self._anchor_screen_y)
        return self.scroll_offset

    def _scroll_limit(self, blocks: list[dict]) -> float:
        normal = float(max(0, self._content_height(blocks) - self._view_height()))
        return max(normal, float(self._min_scroll_max))

    def _anchor_to_message_top(self, msg: dict) -> None:
        blocks = self._build_blocks()
        anchor_y = self._message_y(blocks, msg)
        self._scroll_anchor_msg = msg
        self._anchor_screen_y = 0.0
        if anchor_y is None:
            self.scroll_offset = float(self._max_scroll())
            self._min_scroll_max = self.scroll_offset
            return
        self.scroll_offset = max(0.0, anchor_y)
        self._min_scroll_max = max(0.0, anchor_y)

    def _reset_scroll(self, to_bottom: bool = False) -> None:
        self._scroll_anchor_msg = None
        self._anchor_screen_y = 0.0
        self._min_scroll_max = 0.0
        self.scroll_offset = float(self._max_scroll()) if to_bottom else 0.0

    def _scroll_by(self, delta: int) -> None:
        """Scroll the chat view by delta pixels (positive scrolls up)."""
        if self.state == "unconfigured":
            return
        blocks = self._build_blocks()
        current = self._resolve_scroll_offset(blocks)
        self._scroll_anchor_msg = None
        self._anchor_screen_y = 0.0
        limit = self._scroll_limit(blocks)
        self.scroll_offset = max(0.0, min(limit, current - float(delta)))

    def _scroll_to_top(self) -> None:
        self._scroll_anchor_msg = None
        self._anchor_screen_y = 0.0
        self.scroll_offset = 0.0

    def _scroll_to_bottom(self) -> None:
        blocks = self._build_blocks()
        self._scroll_anchor_msg = None
        self._anchor_screen_y = 0.0
        self._min_scroll_max = 0.0
        self.scroll_offset = float(
            max(0, self._content_height(blocks) - self._view_height())
        )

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
        if self._viewer_image is not None:
            if event.type == pygame.KEYDOWN and event.key in (
                pygame.K_ESCAPE,
                pygame.K_RETURN,
                pygame.K_KP_ENTER,
                pygame.K_SPACE,
            ):
                self._viewer_image = None
                return False
            if event.type == pygame.MOUSEBUTTONDOWN:
                self._viewer_image = None
                return False
            return False
        if self._idle_settings.open:
            return self._idle_settings.handle_event(event)
        if self.overlay_open:
            return self._handle_overlay_event(event)

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return True
            if self.state == "unconfigured":
                return False
            if event.key == pygame.K_i and (
                getattr(event, "mod", 0) & pygame.KMOD_CTRL
            ):
                self._idle_settings.open_overlay()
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
                self._scroll_to_top()
                return False
            if event.key == pygame.K_END:
                self._scroll_to_bottom()
                return False
            if event.key == pygame.K_BACKSPACE:
                if self.input_text:
                    self.input_text = self.input_text[:-1]
                    if self.input_text:
                        self._record_typing_activity(time.monotonic())
                    else:
                        self._reset_typing_timer()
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
                    self._record_typing_activity(time.monotonic())
            return False

        if event.type == getattr(pygame, "MOUSEWHEEL", -1):
            if self.state != "unconfigured" and getattr(event, "y", 0):
                self._scroll_by(event.y * self._arrow_step())
            return False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.state != "unconfigured":
                for rect, filename in self._image_hotspots:
                    if rect.collidepoint(event.pos):
                        self._viewer_image = filename
                        return False
                if self.new_rect.collidepoint(event.pos):
                    self._new_session()
                    return False
                if self.sessions_rect.collidepoint(event.pos):
                    self._open_sessions()
                    return False
                if self.theme_rect.collidepoint(event.pos):
                    self._cycle_theme()
                    return False
                if self.idle_rect.collidepoint(event.pos):
                    self._idle_settings.open_overlay()
                    return False
                if self.send_rect.collidepoint(event.pos):
                    self._submit()
        return False

    def update(self) -> None:
        self.time = time.monotonic() - self._started
        self._refresh_day()
        self._apply_image_results()
        if self.state == "unconfigured":
            return
        with self._lock:
            buffer = self._stream_buffer
            item = self._result
            self._result = None
        if buffer != self._stream_text:
            self._apply_stream_buffer(buffer)
        if item is None:
            return
        seq, kind, result = item
        if seq != self._request_seq:
            return
        self.busy = False
        if kind == "chat_stream":
            self._finish_stream(result)
            return
        if result.ok and result.reply.strip():
            self._add_message("assistant", result.reply.strip())
            self._record_usage(result, result.reply.strip())
        else:
            message = result.message or f"{self.provider_name} request failed."
            self._add_message("error", message)
            if result.usage is not None:
                self._record_usage(result, result.reply or "")
            print(f"{self.provider_name} Chat: {message}", file=sys.stderr)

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

        title = f"{self.provider_name} is not configured."
        if self.title_font is not None:
            rendered = self.title_font.render(title, True, TEXT)
            rect = rendered.get_rect(
                midtop=(self.width // 2, int(self.height * 0.55))
            )
            surface.blit(rendered, rect)

        hint = (
            "Run 'system-screensaver settings' to add your "
            f"{self.provider_name} API key."
        )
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
        bg = BTN_ACCENT_BG if accent else BTN_BG
        border = ACCENT if accent else LINE
        fg = ACCENT if accent else TEXT
        pygame.draw.rect(surface, bg, rect, border_radius=radius)
        pygame.draw.rect(
            surface, border, rect, max(1, int(1 * self.scale)), border_radius=radius
        )
        if self.button_font is not None:
            rendered = self.button_font.render(label, True, fg)
            surface.blit(rendered, rendered.get_rect(center=rect.center))

    def _draw_stat_chip(
        self, surface, x: int, y: int, h: int, label: str, value: str, value_color
    ) -> int:
        pad = max(6, int(9 * self.scale))
        gap = max(4, int(7 * self.scale))
        label_surf = (
            self.hint_font.render(label, True, DIM) if self.hint_font else None
        )
        value_surf = (
            self.stat_font.render(value, True, value_color) if self.stat_font else None
        )
        label_w = label_surf.get_width() if label_surf else 0
        value_w = value_surf.get_width() if value_surf else 0
        w = pad * 2 + label_w + gap + value_w
        rect = pygame.Rect(int(x), int(y), int(w), int(h))
        radius = max(5, int(8 * self.scale))
        pygame.draw.rect(surface, CHIP_BG, rect, border_radius=radius)
        pygame.draw.rect(
            surface,
            CHIP_BORDER,
            rect,
            max(1, int(1 * self.scale)),
            border_radius=radius,
        )
        if label_surf is not None:
            surface.blit(
                label_surf,
                (rect.x + pad, rect.centery - label_surf.get_height() // 2),
            )
        if value_surf is not None:
            surface.blit(
                value_surf,
                (
                    rect.x + pad + label_w + gap,
                    rect.centery - value_surf.get_height() // 2,
                ),
            )
        return rect.right

    def _provider_indicator_text(self, compact: bool = False) -> str:
        provider = self.provider_name.upper()
        if compact:
            return provider
        if self.provider == "groq":
            model = get_groq_model(self.model)
            model_label = str(model.get("short") or model.get("name") or self.model)
        else:
            model = get_model(self.model)
            model_label = str(model.get("short") or "FLASH")
        return f"{provider} · {model_label.upper()}"

    def _draw_header(self, surface) -> None:
        name = self.persona["name"].upper()
        name_width = 0
        title_font = self.header_font
        rendered = title_font.render(name, True, ACCENT) if title_font else None
        if rendered is not None:
            max_title_w = max(
                60,
                self._leftmost_header_button_x()
                - self.margin_x
                - max(8, int(10 * self.scale)),
            )
            if rendered.get_width() > max_title_w:
                base_size = max(15, int(self.unit * 0.050))
                fitted = None
                for size in range(base_size - 1, 10, -1):
                    candidate = self._font(size, bold=True)
                    if candidate is None:
                        continue
                    candidate_rendered = candidate.render(name, True, ACCENT)
                    if candidate_rendered.get_width() <= max_title_w:
                        title_font = candidate
                        fitted = candidate_rendered
                        break
                if fitted is not None:
                    rendered = fitted
                else:
                    shown = name
                    while (
                        len(shown) > 1
                        and title_font is not None
                        and title_font.size(shown + "…")[0] > max_title_w
                    ):
                        shown = shown[:-1]
                    if title_font is not None:
                        rendered = title_font.render(
                            shown.rstrip() + "…", True, ACCENT
                        )
            name_width = rendered.get_width()
            surface.blit(rendered, (self.margin_x, self.header_top))
        self._draw_header_button(surface, self.new_rect, "NEW", accent=True)
        self._draw_header_button(surface, self.sessions_rect, "SESSIONS")
        self._draw_header_button(
            surface,
            self.theme_rect,
            f"THEME: {ui_theme.theme_label(self.theme_id).upper()}",
        )
        self._draw_header_button(surface, self.idle_rect, "IDLE")
        show_peak_dot = self.show_dot and self.provider != "groq"
        if (show_peak_dot or self.clock_mode != "off") and (
            self.token_font is not None or self.hint_font is not None
        ):
            gap = max(8, int(10 * self.scale))
            min_x = self.margin_x + name_width + gap
            right_x = self._leftmost_header_button_x() - gap
            if right_x > min_x:
                inline_radius = max(
                    2, min(self.dot_radius, max(2, self.header_h // 2 - 2))
                )
                draw_indicator_line(
                    surface,
                    right_x,
                    self.header_top + self.header_h // 2,
                    self.token_font or self.hint_font,
                    show_dot=show_peak_dot,
                    clock_mode=self.clock_mode,
                    dot_radius=inline_radius,
                    holidays=self.holidays,
                    now=datetime.now(timezone.utc),
                    min_x=min_x,
                    gap=gap,
                    badge=False,
                    off_peak_color=ACCENT,
                    peak_color=PEAK_COLOR,
                    halo_color=BG_TOP,
                )

        x = self.margin_x
        daily_text = (
            f"{self.daily_best:.0f} WPM" if self.daily_best > 0 else "-- WPM"
        )
        x = self._draw_stat_chip(
            surface,
            x,
            self.chips_top,
            self.chip_h,
            "TODAY BEST",
            daily_text,
            GOLD if self.daily_best > 0 else DIM,
        )
        x += self.chip_gap
        all_time_text = (
            f"{self.all_time_best:.0f} WPM"
            if self.all_time_best > 0
            else "-- WPM"
        )
        x = self._draw_stat_chip(
            surface,
            x,
            self.chips_top,
            self.chip_h,
            "ALL-TIME BEST",
            all_time_text,
            GOLD if self.all_time_best > 0 else DIM,
        )
        x += self.chip_gap
        live = self._live_wpm()
        live_text = f"{live:.0f} WPM" if live is not None else "-- WPM"
        x = self._draw_stat_chip(
            surface,
            x,
            self.chips_top,
            self.chip_h,
            "LIVE",
            live_text,
            ACCENT if live is not None else DIM,
        )

        if self.hint_font is not None:
            hint = "↑/↓ or wheel: scroll   Enter: send   Esc: exit"
            rendered = self.hint_font.render(hint, True, DIM)
            hint_x = self.width - self.margin_x - rendered.get_width()
            if hint_x > x + max(8, int(12 * self.scale)):
                y = self.chips_top + (self.chip_h - rendered.get_height()) // 2
                surface.blit(rendered, (hint_x, y))

        if self.token_font is not None:
            usage = self.session.get("usage", {}) if self.session else {}
            cost_value = 0.0
            try:
                cost_value = float(self.session.get("cost", 0.0) or 0.0) if self.session else 0.0
            except (TypeError, ValueError):
                cost_value = 0.0
            usage_text = (
                f"IN {format_tokens(usage.get('input', 0))}  "
                f"OUT {format_tokens(usage.get('output', 0))}  "
                f"CACHE {format_tokens(usage.get('cache_read', 0))}  "
                f"TOTAL {format_tokens(usage.get('total', 0))}  "
                f"COST ${cost_value:.4f}"
            )
            usage_surf = self.token_font.render(usage_text, True, DIM)
            surface.blit(usage_surf, (self.margin_x, self.usage_top))
            model = (
                get_groq_model(self.model)
                if self.provider == "groq"
                else get_model("deepseek-flash")
            )
            try:
                context_tokens = int(self.session.get("context_tokens", 0) or 0) if self.session else 0
            except (TypeError, ValueError):
                context_tokens = 0
            context_window = int(model.get("context_window", 1_000_000))
            pct = (
                context_tokens / context_window * 100.0
                if context_window
                else 0.0
            )
            pct_text = f"{pct:.1f}%" if pct < 10 else f"{pct:.0f}%"
            ctx_text = (
                f"CTX {format_tokens(context_tokens)}/"
                f"{format_tokens(context_window)} ({pct_text})"
            )
            ctx_surf = self.token_font.render(ctx_text, True, DIM)
            ctx_x = None
            if (
                self.width - self.margin_x - ctx_surf.get_width()
                > self.margin_x + usage_surf.get_width() + 12
            ):
                ctx_x = self.width - self.margin_x - ctx_surf.get_width()
                surface.blit(ctx_surf, (ctx_x, self.usage_top))

            gap_pad = max(8, int(10 * self.scale))
            available_left = self.margin_x + usage_surf.get_width() + gap_pad
            available_right = (
                ctx_x - gap_pad
                if ctx_x is not None
                else self.width - self.margin_x
            )
            if available_right > available_left:
                badge_pad = max(5, int(7 * self.scale))
                badge_h = max(14, self.usage_h + 2)
                badge_radius = max(4, int(6 * self.scale))
                for candidate in (
                    self._provider_indicator_text(False),
                    self._provider_indicator_text(True),
                ):
                    rendered_badge = self.token_font.render(candidate, True, ACCENT)
                    badge_w = rendered_badge.get_width() + badge_pad * 2
                    if badge_w > available_right - available_left:
                        continue
                    badge_rect = pygame.Rect(0, 0, badge_w, badge_h)
                    badge_rect.center = (
                        (available_left + available_right) // 2,
                        self.usage_top + self.usage_h // 2,
                    )
                    pygame.draw.rect(
                        surface, CHIP_BG, badge_rect, border_radius=badge_radius
                    )
                    pygame.draw.rect(
                        surface,
                        CHIP_BORDER,
                        badge_rect,
                        max(1, int(1 * self.scale)),
                        border_radius=badge_radius,
                    )
                    surface.blit(
                        rendered_badge,
                        rendered_badge.get_rect(center=badge_rect.center),
                    )
                    break

        pygame.draw.rect(
            surface,
            LINE,
            pygame.Rect(
                self.margin_x,
                self.header_line_y,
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
        if msg.get("_streaming"):
            role = "streaming"
        return bubble_w, bubble_h, lines, role

    def _build_blocks(self) -> list[dict]:
        blocks: list[dict] = []
        for msg in self.messages:
            if msg.get("hidden"):
                continue
            bubble_w, bubble_h, lines, role = self._message_block(msg)
            blocks.append(
                {
                    "msg": msg,
                    "w": bubble_w,
                    "h": bubble_h,
                    "lines": lines,
                    "role": role,
                }
            )
            if msg.get("role") == "assistant" and self._message_has_image_block(msg):
                side = self._image_side()
                blocks.append(
                    {
                        "msg": msg,
                        "w": side,
                        "h": side,
                        "lines": [],
                        "role": "image",
                    }
                )
        if self.busy and self._stream_msg is None:
            dots = "." * ((int(self.time * 2.2) % 3) + 1)
            typing = {"role": "typing", "content": dots}
            self._layout_message(typing)
            bubble_w, bubble_h, lines, role = self._message_block(typing)
            blocks.append(
                {
                    "msg": typing,
                    "w": bubble_w,
                    "h": bubble_h,
                    "lines": lines,
                    "role": role,
                }
            )
        return blocks

    def _draw_chat_image(self, surface, rect: pygame.Rect, msg: dict) -> None:
        radius = max(6, int(10 * self.scale))
        error = msg.get("image_error") or ""
        pending = bool(msg.get("image_pending")) or (
            not msg.get("image_file") and not error
        )
        if error:
            bg, border, fg = ERROR_BG, ERROR_BORDER, ERROR_TEXT
        else:
            bg, border, fg = ASSIST_BG, ASSIST_BORDER, ACCENT
        pygame.draw.rect(surface, bg, rect, border_radius=radius)
        if msg.get("image_file") and not error:
            path = appconfig.ADVENTURE_IMAGES_DIR / str(msg["image_file"])
            inner = rect.inflate(-max(3, int(4 * self.scale)), -max(3, int(4 * self.scale)))
            cache_key = (str(path), inner.width, inner.height)
            cached = self._image_cache.get(cache_key)
            if cached is None:
                try:
                    loaded = pygame.image.load(str(path))
                    try:
                        loaded = loaded.convert()
                    except Exception:
                        pass
                    cached = pygame.transform.smoothscale(
                        loaded, (max(1, inner.width), max(1, inner.height))
                    )
                except Exception:
                    cached = False
                self._image_cache[cache_key] = cached
            if cached:
                surface.blit(cached, (inner.x, inner.y))
                pygame.draw.rect(
                    surface,
                    border,
                    rect,
                    max(1, int(1 * self.scale)),
                    border_radius=radius,
                )
                return
            error = "Illustration image file is missing."
            bg, border, fg = ERROR_BG, ERROR_BORDER, ERROR_TEXT
            pygame.draw.rect(surface, bg, rect, border_radius=radius)
        pygame.draw.rect(
            surface,
            border,
            rect,
            max(1, int(1 * self.scale)),
            border_radius=radius,
        )
        pad = max(10, int(14 * self.scale))
        title = "Generating illustration..." if pending and not error else "Illustration failed"
        if pending and not error:
            dots = "." * ((int(self.time * 2.2) % 3) + 1)
            title = f"Generating illustration{dots}"
        y = rect.y + pad
        if self.msg_font is not None:
            rendered = self.msg_font.render(title, True, fg if error else ACCENT)
            surface.blit(
                rendered,
                rendered.get_rect(midtop=(rect.centerx, y)),
            )
            y += rendered.get_height() + max(4, int(6 * self.scale))
        body = (
            error
            if error
            else f"Meta {meta_model_name(self.meta_model)} · ~$0.01/image"
        )
        if self.hint_font is not None and body:
            lines = self._wrap(
                body, self.hint_font, max(40, rect.width - pad * 2)
            )
            max_lines = max(1, (rect.bottom - pad - y) // max(1, self.hint_font.get_linesize()))
            lines = lines[:max_lines]
            for line in lines:
                rendered = self.hint_font.render(line, True, fg if error else DIM)
                surface.blit(
                    rendered,
                    rendered.get_rect(midtop=(rect.centerx, y)),
                )
                y += self.hint_font.get_linesize()

    def _draw_chat(self, surface) -> None:
        view_h = self._view_height()
        blocks = self._build_blocks()
        if not blocks:
            return

        total_h = self._content_height(blocks)
        self._image_hotspots = []
        normal_max = max(0, total_h - view_h)
        offset = self._resolve_scroll_offset(blocks)
        y = self.chat_top - offset

        chat_rect = pygame.Rect(0, self.chat_top, self.width, view_h)
        previous_clip = surface.get_clip()
        surface.set_clip(chat_rect)
        for block in blocks:
            bubble_w = block["w"]
            bubble_h = block["h"]
            lines = block["lines"]
            role = block["role"]
            if y + bubble_h >= self.chat_top and y <= self.chat_bottom:
                if role == "image":
                    rect = pygame.Rect(
                        self.margin_x, int(y), int(bubble_w), int(bubble_h)
                    )
                    self._draw_chat_image(surface, rect, block["msg"])
                    if block["msg"].get("image_file") and not block["msg"].get("image_error"):
                        self._image_hotspots.append((rect.copy(), str(block["msg"]["image_file"])))
                else:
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
                        if (
                            role == "streaming"
                            and lines
                            and int(self.time * 2) % 2 == 0
                        ):
                            last_line = lines[-1]
                            cursor_x = (
                                rect.x
                                + self.pad_x
                                + self.msg_font.size(last_line)[0]
                                + 2
                            )
                            cursor_y = (
                                rect.y
                                + self.pad_y
                                + (len(lines) - 1) * self.line_h
                            )
                            pygame.draw.rect(
                                surface,
                                ACCENT,
                                pygame.Rect(
                                    cursor_x,
                                    cursor_y + 2,
                                    max(2, int(2 * self.scale)),
                                    max(4, self.msg_font.get_height() - 4),
                                ),
                            )
            y += bubble_h + self.bubble_gap

        if normal_max > 0:
            track_w = max(4, int(5 * self.scale))
            track_x = self.width - self.margin_x + max(4, int(8 * self.scale))
            track_rect = pygame.Rect(track_x, self.chat_top, track_w, view_h)
            pygame.draw.rect(surface, SCROLL_TRACK, track_rect, border_radius=track_w // 2)
            thumb_h = max(24, int(view_h * view_h / total_h))
            thumb_h = min(view_h, thumb_h)
            travel = max(1, view_h - thumb_h)
            denom = max(float(normal_max), float(self._min_scroll_max))
            ratio = min(1.0, max(0.0, offset / denom)) if denom > 0 else 1.0
            thumb_y = self.chat_top + int(ratio * travel)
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
                shown = self.input_placeholder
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
            bg, fg = ACCENT, ACCENT_FG
        else:
            bg, fg = BTN_DISABLED_BG, DIM
        pygame.draw.rect(surface, bg, self.send_rect, border_radius=radius)
        if self.button_font is not None:
            label = self.button_font.render("SEND", True, fg)
            rect = label.get_rect(center=self.send_rect.center)
            surface.blit(label, rect)

    def _draw_sessions_overlay(self, surface) -> None:
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill(OVERLAY_DIM)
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
        pygame.draw.rect(surface, PANEL_BG, panel, border_radius=radius)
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
            row_bg = ROW_SELECTED if active else ROW_BG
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

    def _draw_image_viewer(self, surface) -> None:
        if not self._viewer_image:
            return
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 235))
        surface.blit(dim, (0, 0))
        path = appconfig.ADVENTURE_IMAGES_DIR / str(self._viewer_image)
        footer_h = max(20, int(self.unit * 0.052))
        margin = max(10, int(self.width * 0.04))
        max_w = max(40, self.width - margin * 2)
        max_h = max(40, self.height - margin * 2 - footer_h)
        cache_key = (str(path), -max_w, -max_h)
        cached = self._image_cache.get(cache_key)
        if cached is None:
            try:
                loaded = pygame.image.load(str(path))
                try:
                    loaded = loaded.convert()
                except Exception:
                    pass
                src_w, src_h = loaded.get_size()
                scale = min(max_w / max(1, src_w), max_h / max(1, src_h))
                target = (
                    max(1, int(src_w * scale)),
                    max(1, int(src_h * scale)),
                )
                cached = pygame.transform.smoothscale(loaded, target)
            except Exception:
                cached = False
            self._image_cache[cache_key] = cached
        if cached:
            rect = cached.get_rect(center=(self.width // 2, margin + max_h // 2))
            pygame.draw.rect(
                surface,
                LINE,
                rect.inflate(max(4, int(6 * self.scale)), max(4, int(6 * self.scale))),
                max(1, int(2 * self.scale)),
                border_radius=max(5, int(8 * self.scale)),
            )
            surface.blit(cached, rect)
        elif self.msg_font is not None:
            rendered = self.msg_font.render(
                "Illustration image file is missing.", True, ERROR_TEXT
            )
            surface.blit(
                rendered, rendered.get_rect(center=(self.width // 2, self.height // 2))
            )
        if self.hint_font is not None:
            caption = (
                f"META · {meta_model_name(self.meta_model).upper()}   "
                "Click / Esc: close"
            )
            rendered = self.hint_font.render(caption, True, TEXT)
            surface.blit(
                rendered,
                rendered.get_rect(
                    midbottom=(self.width // 2, self.height - margin // 2)
                ),
            )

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
        if self._idle_settings.open:
            self._idle_settings.draw(surface)
        if self._viewer_image is not None:
            self._draw_image_viewer(surface)
