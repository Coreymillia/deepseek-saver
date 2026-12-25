#!/usr/bin/env python3
"""Interactive DeepSeek coding workspace.

A full-screen, terminal-style workspace with:
- workspace selection (browse or type a path)
- AGENT / SHELL mode toggle
- DeepSeek chat with streaming replies (Flash or V4 Pro)
- shell command execution in the selected workspace
- persistent per-workspace transcript, usage/cost, and input history
- token/context/cost footer with automatic off-peak 50% pricing
"""

from __future__ import annotations

import difflib
import os
import re
import shutil
import shlex
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pygame

import clipboard
import config as appconfig
import workspace_store
import workspace_tools
import ui_theme
from idle_settings import ChatbotIdleSettings
from deepseek_chat import (
    DEEPSEEK_THINKING_LABELS,
    DEEPSEEK_THINKING_MODES,
    GreetingResult,
    stream_chat_request,
)
from deepseek_models import (
    compute_cost,
    estimate_usage,
    format_tokens,
    get_model,
    model_short,
    normalize_model_id,
    normalize_usage,
)
from overlay import draw_indicator_line, is_deepseek_peak

ACCENT = (0, 191, 255)
TEXT = (236, 242, 255)
DIM = (138, 154, 190)
OUTPUT_TEXT = (178, 192, 222)
NARRATION_TEXT = (112, 130, 168)
USER_BG = (18, 28, 54)
USER_BORDER = (40, 64, 106)
TOOL_CALL_BG = (16, 32, 32)
TOOL_CALL_BORDER = (38, 84, 78)
TOOL_RESULT_BG = (14, 22, 30)
TOOL_RESULT_BORDER = (36, 58, 78)
SHELL_CMD_BG = (28, 24, 16)
SHELL_CMD_BORDER = (88, 70, 34)
SHELL_OUT_BG = (13, 18, 28)
ERROR_BG = (42, 18, 24)
ERROR_BORDER = (120, 46, 58)
DIFF_DEL_BG = (68, 26, 34)
DIFF_DEL_FG = (255, 176, 186)
DIFF_ADD_BG = (22, 56, 38)
DIFF_ADD_FG = (158, 238, 180)
LINE = (52, 72, 112)
INPUT_BG = (12, 18, 36)
PANEL_BG = (12, 18, 36)
ROW_BG = (20, 27, 50)
ROW_SELECTED = (20, 42, 68)
GOLD = (255, 214, 110)
ERROR_TEXT = (255, 130, 146)
BG_TOP = (10, 16, 34)
BG_BOTTOM = (3, 5, 14)
BTN_BG = (18, 26, 48)
ACCENT_FG = (4, 10, 20)
OVERLAY_DIM = (2, 4, 10, 190)
SCROLL_TRACK = (20, 28, 49)
SELECTION_BG = (28, 70, 120)
SELECTION_PANEL_BG = (40, 86, 140)
USER_TEXT = (244, 247, 255)
ASSISTANT_TEXT = (246, 249, 255)
TOOL_CALL_TEXT = (206, 224, 240)
SHELL_CMD_TEXT = (248, 240, 214)
DONE_FG = (126, 220, 160)
DONE_TEXT = (150, 196, 166)
DENY_BG = (46, 24, 32)
PEAK_COLOR = (255, 70, 70)


def apply_theme(theme_id: str) -> None:
    global ACCENT, TEXT, DIM, OUTPUT_TEXT, NARRATION_TEXT, USER_BG, USER_BORDER
    global TOOL_CALL_BG, TOOL_CALL_BORDER, TOOL_RESULT_BG, TOOL_RESULT_BORDER
    global SHELL_CMD_BG, SHELL_CMD_BORDER, SHELL_OUT_BG
    global ERROR_BG, ERROR_BORDER, ERROR_TEXT, DIFF_DEL_BG, DIFF_DEL_FG
    global DIFF_ADD_BG, DIFF_ADD_FG, LINE, INPUT_BG, PANEL_BG, ROW_BG
    global ROW_SELECTED, GOLD
    global BG_TOP, BG_BOTTOM, BTN_BG, ACCENT_FG, OVERLAY_DIM, SCROLL_TRACK
    global SELECTION_BG, SELECTION_PANEL_BG, USER_TEXT, ASSISTANT_TEXT
    global TOOL_CALL_TEXT, SHELL_CMD_TEXT, DONE_FG, DONE_TEXT, DENY_BG, PEAK_COLOR
    theme = ui_theme.get_theme(theme_id)
    ACCENT = theme["accent"]
    TEXT = theme["text"]
    DIM = theme["dim"]
    OUTPUT_TEXT = theme["output_text"]
    NARRATION_TEXT = theme["narration_text"]
    USER_BG = theme["user_panel_bg"]
    USER_BORDER = theme["user_panel_border"]
    TOOL_CALL_BG = theme["tool_call_bg"]
    TOOL_CALL_BORDER = theme["tool_call_border"]
    TOOL_RESULT_BG = theme["tool_result_bg"]
    TOOL_RESULT_BORDER = theme["tool_result_border"]
    SHELL_CMD_BG = theme["shell_cmd_bg"]
    SHELL_CMD_BORDER = theme["shell_cmd_border"]
    SHELL_OUT_BG = theme["shell_out_bg"]
    ERROR_BG = theme["panel_error_bg"]
    ERROR_BORDER = theme["panel_error_border"]
    ERROR_TEXT = theme["panel_error_text"]
    DIFF_DEL_BG = theme["diff_del_bg"]
    DIFF_DEL_FG = theme["diff_del_fg"]
    DIFF_ADD_BG = theme["diff_add_bg"]
    DIFF_ADD_FG = theme["diff_add_fg"]
    LINE = theme["line"]
    INPUT_BG = theme["input_bg"]
    PANEL_BG = theme["panel_bg"]
    ROW_BG = theme["row_bg"]
    ROW_SELECTED = theme["row_selected"]
    GOLD = theme["gold"]
    BG_TOP = theme["bg_top"]
    BG_BOTTOM = theme["bg_bottom"]
    BTN_BG = theme["button_bg"]
    ACCENT_FG = theme["accent_fg"]
    OVERLAY_DIM = theme["overlay_dim"]
    SCROLL_TRACK = theme["scroll_track"]
    SELECTION_BG = theme["selection_bg"]
    SELECTION_PANEL_BG = theme["selection_panel_bg"]
    USER_TEXT = theme["user_text"]
    ASSISTANT_TEXT = theme["assistant_text"]
    TOOL_CALL_TEXT = theme["tool_call_text"]
    SHELL_CMD_TEXT = theme["shell_cmd_text"]
    DONE_FG = theme["done_fg"]
    DONE_TEXT = theme["done_text"]
    DENY_BG = theme["deny_bg"]
    PEAK_COLOR = theme["peak_color"]


ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
MAX_SHELL_OUTPUT_CHARS = 60_000


def _strip_ansi(line: str) -> str:
    line = ANSI_RE.sub("", line)
    if "\r" in line:
        line = line.split("\r")[-1]
    return line


class DeepSeekWorkspace:
    """Terminal-style DeepSeek coding workspace mode."""

    interactive = True
    show_cursor = True
    # The workspace draws the DeepSeek dot/UTC clock in its own footer
    # instead of letting the global top-right overlay cover header buttons.
    handles_own_overlay = True
    supports_idle_effect = True
    MAX_INPUT_LEN = 1200

    def __init__(self, width: int, height: int, workspace: str | None = None) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        cfg = appconfig.load_config()
        self.api_key = cfg.get("deepseek_api_key", "")
        self.thinking = cfg.get("deepseek_workspace_thinking", "off")
        if self.thinking not in DEEPSEEK_THINKING_MODES:
            self.thinking = "off"
        self.holidays = set(cfg.get("deepseek_holidays", []))
        self.show_dot = bool(cfg.get("deepseek_dot", False))
        clock_mode = cfg.get("deepseek_clock", "off")
        self.clock_mode = clock_mode if clock_mode in ("off", "24h", "12h") else "off"
        self.dot_radius = max(1, int(cfg.get("deepseek_dot_size", 4)))
        self.model_id = normalize_model_id(cfg.get("deepseek_workspace_model"))
        self.theme_id = ui_theme.normalize_theme(cfg.get("deepseek_theme"))
        apply_theme(self.theme_id)
        self._idle_settings = ChatbotIdleSettings(self)
        self.confirm_mode = cfg.get("deepseek_workspace_confirm", "once")
        if self.confirm_mode not in appconfig.WORKSPACE_CONFIRM_MODES:
            self.confirm_mode = "once"

        self._started = time.monotonic()
        self.time = 0.0
        self._result = None
        self._lock = threading.Lock()
        self._request_seq = 0
        self._stream_buffer = ""
        self._stream_msg: dict | None = None
        self._stream_text = ""
        self._stream_session_msg: dict | None = None
        self._last_stream_save = 0.0
        self._request_model_id = self.model_id
        self._request_off_peak = False
        self._request_system_prompt = ""
        self._request_history: list[dict] = []
        self.busy = False
        self._agent_turns = 0
        self._pending_tool_calls: list[dict] = []
        self._pending_tool_index = 0
        self._tool_result = None
        self._tool_running = False
        self._tool_running_name = ""
        self._tool_cancel_event = None
        self._pending_tool_diffs: dict[str, list[dict]] = {}
        self._follow_bottom = False
        self._agent_done = False
        self._agent_done_text = "Done"
        self._confirm = None
        self._confirm_allow_rect = pygame.Rect(0, 0, 0, 0)
        self._confirm_deny_rect = pygame.Rect(0, 0, 0, 0)

        self._shell_lock = threading.Lock()
        self._shell_running = False
        self._shell_proc: subprocess.Popen | None = None
        self._shell_output_msg: dict | None = None
        self._shell_pending_lines: list[str] = []
        self._shell_done: tuple[int | None, str] | None = None
        self._shell_output_chars = 0
        self._shell_thread: threading.Thread | None = None

        self._notice = ""
        self._notice_until = 0.0
        self._selecting = False
        self._selection_start: tuple[int, int] | None = None
        self._selection_end: tuple[int, int] | None = None
        self._selection_click_pos: tuple[int, int] | None = None
        self._transcript_lines: list[dict] = []
        self._tool_block_rects: list[tuple[pygame.Rect, dict]] = []

        self._fonts: dict[tuple[int, bool, bool], object] = {}
        self.bg = self._build_background()

        margin_x = max(16, int(self.width * 0.045))
        self.margin_x = margin_x
        self.pad_x = max(8, int(11 * self.scale))
        self.pad_y = max(5, int(7 * self.scale))
        self.gap = max(6, int(9 * self.scale))

        mono_size = max(12, int(self.unit * 0.034))
        self.mono = self._font(mono_size, mono=True)
        self.mono_italic = self._font(mono_size, mono=True, italic=True)
        self.mono_small = self._font(max(9, int(self.unit * 0.023)), mono=True)
        self.header_font = self._font(max(14, int(self.unit * 0.045)), bold=True)
        self.button_font = self._font(max(9, int(self.unit * 0.024)), bold=True)
        self.path_font = self._font(max(10, int(self.unit * 0.026)), mono=True)
        self.title_font = self._font(max(15, int(self.unit * 0.050)), bold=True)
        self.picker_font = self._font(max(11, int(self.unit * 0.029)), mono=True)

        self.line_h = int(
            (self.mono.get_linesize() if self.mono else 18) * 1.16
        )
        self.char_w = max(1, self.mono.size("M")[0] if self.mono else 8)
        self.gutter_w = max(
            self.char_w * 2, self.mono.size("◆ ")[0] if self.mono else 16
        )
        self.text_x = self.margin_x + self.gutter_w
        self.max_text_w = max(60, self.width - self.margin_x - self.text_x)
        self.max_cols = max(20, self.max_text_w // self.char_w)

        self.header_top = max(10, int(self.height * 0.03))
        self.header_h = self.header_font.get_height() if self.header_font else 22
        self.button_h = max(22, min(30, self.header_h + 4))
        self.button_y = self.header_top + (self.header_h - self.button_h) // 2
        self.row2_y = self.header_top + self.header_h + max(4, int(6 * self.scale))
        self.row2_button_h = max(20, int(self.unit * 0.048))
        self.row2_h = max(
            self.path_font.get_height() if self.path_font else 14,
            self.mono_small.get_height() if self.mono_small else 12,
            self.row2_button_h,
        )
        self.ctx_reserved_width = (
            self.mono_small.size("CTX 999.9k/1.0M (100%)")[0]
            if self.mono_small
            else 160
        ) + max(8, int(10 * self.scale))
        self.header_line_y = self.row2_y + self.row2_h + max(5, int(7 * self.scale))
        self.transcript_top = self.header_line_y + max(6, int(8 * self.scale))

        input_h = max(34, int(self.unit * 0.090))
        bottom_margin = max(6, int(self.height * 0.020))
        self.status_h = max(
            14, (self.mono_small.get_height() if self.mono_small else 12) + 2
        )
        self.status_y = self.height - bottom_margin - self.status_h
        input_y = self.status_y - max(4, int(6 * self.scale)) - input_h
        self.input_rect = pygame.Rect(
            margin_x, input_y, self.width - margin_x * 2, input_h
        )
        self.transcript_bottom = self.input_rect.y - max(6, int(8 * self.scale))

        self.theme_rect = pygame.Rect(0, 0, 0, 0)
        self.sessions_rect = pygame.Rect(0, 0, 0, 0)
        self.new_session_rect = pygame.Rect(0, 0, 0, 0)
        self.idle_rect = pygame.Rect(0, 0, 0, 0)
        self.reasoning_rect = pygame.Rect(0, 0, 0, 0)
        self.model_rect = pygame.Rect(0, 0, 0, 0)
        self.mode_rect = pygame.Rect(0, 0, 0, 0)
        self.workspace_rect = pygame.Rect(0, 0, 0, 0)

        # Persistent workspace state.
        self.store = workspace_store.load_store()
        had_last = bool(self.store.get("last_workspace"))
        start_path = None
        if workspace:
            start_path = workspace_store.normalize_workspace(workspace)
        if start_path is None and had_last:
            start_path = workspace_store.normalize_workspace(
                self.store.get("last_workspace")
            )
        if start_path is None:
            start_path = workspace_store.normalize_workspace(Path.home()) or "/"
        self.workspace = start_path
        self.entry = workspace_store.set_active_workspace(self.store, self.workspace)

        self.messages: list[dict] = []
        self.mode = "agent"
        self.history: list[str] = []
        self.history_index = 0
        self.history_draft = ""
        self.input_text = ""
        self.scroll_offset = 0.0
        self._scroll_anchor_msg: dict | None = None
        self._anchor_screen_y = 0.0
        self._min_scroll_max = 0.0

        self.picker_open = False
        self.picker_dir = self.workspace
        self.picker_path_text = ""
        self.picker_mode = "browse"
        self.picker_new_name = ""
        self.picker_selected = 0
        self.picker_scroll = 0
        self.picker_message = ""
        self._picker_entries: list[dict] = []
        self._picker_rows: list[tuple[pygame.Rect, int]] = []
        self._picker_visible = 5
        self._picker_panel = pygame.Rect(0, 0, 0, 0)
        self.session_overlay_open = False
        self._session_rows: list[tuple[pygame.Rect, str]] = []
        self._session_list_scroll = 0
        self._session_visible_rows = 5
        self._session_overlay_panel = pygame.Rect(0, 0, 0, 0)
        self.session = None

        self._load_workspace_entry()
        self._update_button_rects()
        if not had_last and not workspace:
            self._open_picker()

    # --- setup helpers ---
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
        self, size: int, bold: bool = False, mono: bool = False, italic: bool = False
    ):
        key = (size, bold, mono, italic)
        font = self._fonts.get(key)
        if font is None:
            families = (
                "dejavusansmono,liberationmono,monospace"
                if mono
                else "dejavusans,arial,helvetica"
            )
            try:
                font = pygame.font.SysFont(
                    families, size, bold=bold, italic=italic
                )
            except Exception:
                try:
                    font = pygame.font.Font(None, size)
                except Exception:
                    font = False
            self._fonts[key] = font
        return font or None

    def _update_button_rects(self) -> None:
        pad = max(6, int(9 * self.scale))
        gap = max(5, int(7 * self.scale))
        labels = (
            "WORKSPACE",
            f"MODE: {self.mode.upper()}",
            f"MODEL: {model_short(self.model_id)}",
            f"REASON: {DEEPSEEK_THINKING_LABELS.get(self.thinking, 'Off').upper()}",
        )
        widths = []
        for label in labels:
            w = self.button_font.size(label)[0] if self.button_font else len(label) * 7
            widths.append(max(48, w + pad * 2))
        right = self.width - self.margin_x
        workspace_w = widths[0]
        self.workspace_rect = pygame.Rect(
            right - workspace_w, self.button_y, workspace_w, self.button_h
        )
        mode_right = self.workspace_rect.x - gap
        mode_w = widths[1]
        self.mode_rect = pygame.Rect(
            mode_right - mode_w, self.button_y, mode_w, self.button_h
        )
        model_right = self.mode_rect.x - gap
        model_w = widths[2]
        self.model_rect = pygame.Rect(
            model_right - model_w, self.button_y, model_w, self.button_h
        )
        reasoning_right = self.model_rect.x - gap
        reasoning_w = widths[3]
        self.reasoning_rect = pygame.Rect(
            reasoning_right - reasoning_w, self.button_y, reasoning_w, self.button_h
        )
        theme_label = f"THEME: {ui_theme.theme_label(self.theme_id).upper()}"
        theme_w = max(
            60,
            (self.button_font.size(theme_label)[0] if self.button_font else 80)
            + pad * 2,
        )
        theme_right = self.width - self.margin_x - self.ctx_reserved_width
        theme_y = self.row2_y + (self.row2_h - self.row2_button_h) // 2
        self.theme_rect = pygame.Rect(
            theme_right - theme_w, theme_y, theme_w, self.row2_button_h
        )
        sessions_label = "SESSIONS"
        sessions_w = max(
            64,
            (self.button_font.size(sessions_label)[0] if self.button_font else 54)
            + pad * 2,
        )
        sessions_right = self.theme_rect.x - gap
        self.sessions_rect = pygame.Rect(
            sessions_right - sessions_w, theme_y, sessions_w, self.row2_button_h
        )
        new_label = "NEW"
        new_w = max(
            42,
            (self.button_font.size(new_label)[0] if self.button_font else 28)
            + pad * 2,
        )
        new_right = self.sessions_rect.x - gap
        self.new_session_rect = pygame.Rect(
            new_right - new_w, theme_y, new_w, self.row2_button_h
        )
        idle_label = "IDLE"
        idle_w = max(
            42,
            (self.button_font.size(idle_label)[0] if self.button_font else 32)
            + pad * 2,
        )
        idle_right = self.new_session_rect.x - gap
        self.idle_rect = pygame.Rect(
            idle_right - idle_w, theme_y, idle_w, self.row2_button_h
        )

    def _load_workspace_entry(self) -> None:
        self.entry = workspace_store.set_active_workspace(self.store, self.workspace)
        self.session = workspace_store.get_active_session(self.entry)
        self.mode = self.entry.get("mode", "agent")
        if self.mode not in ("agent", "shell"):
            self.mode = "agent"
        self.history = list(self.entry.get("history", []))
        self.history_index = len(self.history)
        self.history_draft = ""
        self._load_session_messages()
        self.input_text = ""
        self._agent_done = False
        self.session_overlay_open = False
        self._session_rows = []
        self._reset_scroll(to_bottom=bool(self.messages))

    # --- message layout ---
    def _wrap_terminal(self, text: str) -> list[str]:
        lines: list[str] = []
        if text is None:
            text = ""
        for raw_line in text.expandtabs(4).splitlines() or [""]:
            if not raw_line:
                lines.append("")
                continue
            while len(raw_line) > self.max_cols:
                lines.append(raw_line[: self.max_cols])
                raw_line = raw_line[self.max_cols :]
            lines.append(raw_line)
        return lines or [""]

    def _layout_message(self, msg: dict) -> None:
        msg["_lines"] = self._wrap_terminal(msg.get("content", ""))

    def _add_message(
        self,
        role: str,
        content: str,
        persist: bool = True,
        save: bool = True,
        **extra,
    ) -> dict:
        msg = {"role": role, "content": content}
        msg.update(extra)
        self._layout_message(msg)
        self.messages.append(msg)
        valid_roles = {
            "user",
            "assistant",
            "shell",
            "output",
            "error",
            "system",
            "tool",
        }
        if persist and role in valid_roles and self.session is not None:
            session_messages = self.session.setdefault("messages", [])
            entry_msg = {"role": role, "content": content}
            for key in ("tool_calls", "tool_call_id", "name", "write_diff"):
                if key in extra:
                    entry_msg[key] = extra[key]
            session_messages.append(entry_msg)
            msg["_entry_msg"] = entry_msg
            now = time.time()
            self.session["updated"] = now
            self.entry["updated"] = now
            if save:
                workspace_store.save_store(self.store)
        return msg

    # --- scrolling ---
    def _view_height(self) -> int:
        return max(1, self.transcript_bottom - self.transcript_top)

    def _arrow_step(self) -> int:
        return max(30, int(self.line_h * 2))

    def _block_height(self, block: dict) -> int:
        pad_y = int(block.get("pad_y", 0) or 0)
        return max(1, len(block["lines"])) * self.line_h + pad_y * 2

    def _content_height(self, blocks: list[dict] | None = None) -> int:
        if blocks is None:
            blocks = self._build_blocks()
        if not blocks:
            return 0
        return sum(self._block_height(b) for b in blocks) + self.gap * (len(blocks) - 1)

    def _max_scroll(self) -> int:
        blocks = self._build_blocks()
        return max(0, self._content_height(blocks) - self._view_height())

    def _message_y(self, blocks: list[dict], msg: dict) -> float | None:
        y = 0.0
        for block in blocks:
            if block["msg"] is msg:
                return y
            y += self._block_height(block) + self.gap
        return None

    def _resolve_scroll_offset(self, blocks: list[dict] | None = None) -> float:
        if blocks is None:
            blocks = self._build_blocks()
        if self._scroll_anchor_msg is not None:
            anchor_y = self._message_y(blocks, self._scroll_anchor_msg)
            if anchor_y is not None:
                return max(0.0, anchor_y - self._anchor_screen_y)
        if self._follow_bottom:
            return float(
                max(0, self._content_height(blocks) - self._view_height())
            )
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
        self._follow_bottom = bool(to_bottom)
        self.scroll_offset = float(self._max_scroll()) if to_bottom else 0.0

    def _scroll_by(self, delta: int) -> None:
        blocks = self._build_blocks()
        current = self._resolve_scroll_offset(blocks)
        self._scroll_anchor_msg = None
        self._anchor_screen_y = 0.0
        normal_max = float(
            max(0, self._content_height(blocks) - self._view_height())
        )
        if normal_max <= 0:
            self.scroll_offset = 0.0
            return
        limit = self._scroll_limit(blocks)
        new_offset = max(0.0, min(limit, current - float(delta)))
        self.scroll_offset = new_offset
        self._follow_bottom = new_offset >= normal_max - 1.0

    def _scroll_to_top(self) -> None:
        self._scroll_anchor_msg = None
        self._anchor_screen_y = 0.0
        self._follow_bottom = False
        self.scroll_offset = 0.0

    def _scroll_to_bottom(self) -> None:
        blocks = self._build_blocks()
        self._scroll_anchor_msg = None
        self._anchor_screen_y = 0.0
        self._min_scroll_max = 0.0
        self._follow_bottom = True
        self.scroll_offset = float(
            max(0, self._content_height(blocks) - self._view_height())
        )

    # --- streaming request / persistence ---
    def _persist_stream_partial(self, text: str) -> None:
        content = text.strip()
        if not content:
            return
        if self._stream_session_msg is not None:
            self._stream_session_msg["content"] = content
        else:
            entry_msg = {"role": "assistant", "content": content}
            self.session.setdefault("messages", []).append(entry_msg)
            self._stream_session_msg = entry_msg
        now = time.time()
        self.session["updated"] = now
        self.entry["updated"] = now
        workspace_store.save_store(self.store)

    def _flush_stream_partial(self) -> None:
        with self._lock:
            buffered = self._stream_buffer
        text = (buffered or self._stream_text).strip()
        if text:
            self._persist_stream_partial(text)

    def _reset_stream_state(self) -> None:
        with self._lock:
            self._stream_buffer = ""
        self._stream_msg = None
        self._stream_text = ""
        self._stream_session_msg = None
        self._last_stream_save = 0.0

    def _cancel_pending(self) -> None:
        self._flush_stream_partial()
        with self._lock:
            self._request_seq += 1
            self._result = None
            self._stream_buffer = ""
            self._tool_result = None
        self._stream_msg = None
        self._stream_text = ""
        self._stream_session_msg = None
        self._last_stream_save = 0.0
        self._pending_tool_calls = []
        self._pending_tool_index = 0
        self._pending_tool_diffs = {}
        cancel_event = self._tool_cancel_event
        if cancel_event is not None:
            cancel_event.set()
        self._confirm = None
        self._tool_running = False
        self._tool_running_name = ""
        self._tool_cancel_event = None
        self._agent_turns = 0
        self._agent_done = False
        self.busy = False

    def _workspace_context_prompt(self) -> str:
        try:
            names = sorted(os.listdir(self.workspace), key=str.lower)
        except OSError:
            names = []
        lines = []
        for name in names[:80]:
            full = os.path.join(self.workspace, name)
            lines.append(name + ("/" if os.path.isdir(full) else ""))
        if len(names) > 80:
            lines.append(f"... ({len(names) - 80} more entries)")
        listing = "\n".join(lines) if lines else "(empty directory)"
        return (
            "You are DeepSeek, a coding agent working in the user's workspace at:\n"
            f"{self.workspace}\n\n"
            "You can call tools to inspect files (list_files, read_file, search_files) and "
            "to make changes (write_file, edit_file) or run commands (run_command). "
            "File edits and shell commands ALWAYS require the user's confirmation before "
            "they execute; if the user denies a tool call, respect that and ask how to proceed. "
            "Inspect files before editing, make minimal focused changes, and summarize what you did. "
            "Answer clearly and practically with plain text/code blocks.\n\n"
            "Top-level workspace entries:\n"
            f"{listing}"
        )

    def _on_stream_delta(self, seq: int, chunk: str) -> None:
        if not chunk:
            return
        with self._lock:
            if seq == self._request_seq:
                self._stream_buffer += chunk

    def _is_cancelled(self, seq: int) -> bool:
        with self._lock:
            return seq != self._request_seq

    def _start_stream_request(self, history: list[dict], system_prompt: str) -> None:
        with self._lock:
            self._request_seq += 1
            seq = self._request_seq
            self._result = None
            self._stream_buffer = ""
        self._stream_msg = None
        self._stream_text = ""
        self._stream_session_msg = None
        self._last_stream_save = 0.0
        self._request_model_id = self.model_id
        self._request_system_prompt = system_prompt
        self._request_history = history
        self._request_off_peak = not is_deepseek_peak(
            datetime.now(timezone.utc), self.holidays
        )
        self.busy = True

        persona = {"id": "workspace", "name": "Workspace", "prompt": system_prompt}
        model_id = self.model_id
        thinking = self.thinking
        api_key = self.api_key

        def run() -> None:
            try:
                result = stream_chat_request(
                    api_key,
                    persona,
                    history,
                    on_delta=lambda chunk: self._on_stream_delta(seq, chunk),
                    thinking=thinking,
                    model=model_id,
                    max_tokens=8192,
                    cancel_check=lambda: self._is_cancelled(seq),
                    tools=workspace_tools.WORKSPACE_TOOLS,
                )
            except Exception as exc:  # noqa: BLE001 - network errors vary
                result = GreetingResult(False, f"DeepSeek request failed: {exc}")
            with self._lock:
                if seq == self._request_seq:
                    self._result = (seq, "workspace_stream", result)

        threading.Thread(target=run, daemon=True).start()

    def _apply_stream_buffer(self, buffer: str) -> None:
        self._stream_text = buffer
        if self._stream_msg is None:
            if not buffer:
                return
            msg = {"role": "assistant", "content": buffer, "_streaming": True}
            self._layout_message(msg)
            self.messages.append(msg)
            self._stream_msg = msg
        else:
            self._stream_msg["content"] = buffer
            self._layout_message(self._stream_msg)
        now = time.monotonic()
        if buffer.strip() and now - self._last_stream_save >= 0.5:
            self._persist_stream_partial(buffer)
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
        cost = compute_cost(self._request_model_id, usage, self._request_off_peak)
        workspace_store.add_usage(
            self.store,
            self.workspace,
            tokens,
            cost,
            tokens["total"],
        )
        self.entry = workspace_store.get_entry(self.store, self.workspace)
        self.session = workspace_store.get_active_session(self.entry)

    def _finalize_assistant_message(
        self, text: str, tool_calls: list[dict] | None = None
    ) -> dict | None:
        msg = self._stream_msg
        if msg is None:
            if not text and not tool_calls:
                return None
            msg = {"role": "assistant", "content": text}
            self.messages.append(msg)
        else:
            msg["content"] = text
            msg.pop("_streaming", None)
        if tool_calls:
            msg["tool_calls"] = list(tool_calls)
        else:
            msg.pop("tool_calls", None)
        self._layout_message(msg)
        entry_msg = self._stream_session_msg or msg.get("_entry_msg")
        if entry_msg is None:
            entry_msg = {"role": "assistant", "content": text}
            self.session.setdefault("messages", []).append(entry_msg)
            msg["_entry_msg"] = entry_msg
        entry_msg["content"] = text
        if tool_calls:
            entry_msg["tool_calls"] = list(tool_calls)
        else:
            entry_msg.pop("tool_calls", None)
        now = time.time()
        self.session["updated"] = now
        self.entry["updated"] = now
        workspace_store.save_store(self.store)
        return msg

    def _api_history(self) -> list[dict]:
        history: list[dict] = []
        for msg in self.messages:
            role = msg.get("role")
            content = msg.get("content", "")
            if role == "user" and isinstance(content, str) and content:
                history.append({"role": "user", "content": content})
            elif role == "assistant":
                entry: dict = {
                    "role": "assistant",
                    "content": content if isinstance(content, str) else "",
                }
                tool_calls = msg.get("tool_calls")
                if isinstance(tool_calls, list) and tool_calls:
                    entry["tool_calls"] = tool_calls
                if entry["content"] or entry.get("tool_calls"):
                    history.append(entry)
            elif role == "tool":
                call_id = msg.get("tool_call_id")
                if isinstance(call_id, str) and call_id:
                    history.append(
                        {
                            "role": "tool",
                            "tool_call_id": call_id,
                            "content": content if isinstance(content, str) else "",
                        }
                    )
        return history

    def _start_agent_request(self) -> None:
        if self._agent_turns >= 12:
            self.busy = False
            self._pending_tool_calls = []
            self._pending_tool_index = 0
            self._agent_done = False
            self._add_message(
                "system",
                "Done — stopped after 12 tool rounds without a final answer.",
            )
            self._notice_message("Done (12 tool-round limit reached)")
            return
        self._agent_turns += 1
        history = self._api_history()
        self._start_stream_request(history, self._workspace_context_prompt())

    def _handle_agent_result(self, result: GreetingResult) -> None:
        result_text = (result.reply or "").strip()
        streamed = self._stream_text.strip()
        final_text = result_text or streamed
        tool_calls = result.tool_calls if isinstance(result.tool_calls, list) else []
        if result.ok and (final_text or tool_calls):
            finalized_msg = self._finalize_assistant_message(final_text, tool_calls)
            self._record_usage(result, final_text)
            self._reset_stream_state()
            if tool_calls:
                self._pending_tool_calls = list(tool_calls)
                self._pending_tool_index = 0
                self._agent_done = False
                self._process_next_tool_call()
            else:
                self.busy = False
                self._pending_tool_calls = []
                self._pending_tool_index = 0
                self._agent_done = True
                self._agent_done_text = "Done"
                self._maybe_stop_at_final_answer(finalized_msg)
                self._notice_message("Done")
            return

        message = result.message or "DeepSeek response did not contain reply text"
        if streamed:
            self._finalize_assistant_message(streamed, None)
        elif self._stream_msg is not None:
            try:
                self.messages.remove(self._stream_msg)
            except ValueError:
                pass
        self._add_message("error", message)
        if result.usage is not None:
            self._record_usage(result, streamed)
        print(f"DeepSeek Workspace: {message}", file=sys.stderr)
        self._reset_stream_state()
        self.busy = False
        self._pending_tool_calls = []
        self._pending_tool_index = 0
        self._agent_done = False

    def _maybe_stop_at_final_answer(self, msg: dict | None) -> None:
        if msg is None or not self._follow_bottom:
            return
        blocks = self._build_blocks()
        normal_max = float(
            max(0, self._content_height(blocks) - self._view_height())
        )
        final_y = self._message_y(blocks, msg)
        if final_y is not None and final_y < normal_max - 1.0:
            self._scroll_anchor_msg = None
            self._anchor_screen_y = 0.0
            self._follow_bottom = False
            self.scroll_offset = max(0.0, final_y)

    def _cancel_agent(self) -> None:
        was_active = bool(
            self.busy or self._tool_running or self._confirm is not None
        )
        pending_calls = list(self._pending_tool_calls)
        with self._lock:
            buffered = self._stream_buffer
            self._request_seq += 1
            self._result = None
            self._stream_buffer = ""
            self._tool_result = None
            cancel_event = self._tool_cancel_event
            self._tool_cancel_event = None
        if cancel_event is not None:
            cancel_event.set()
        # Keep any text already streamed for this turn.
        if buffered and buffered != self._stream_text:
            self._apply_stream_buffer(buffered)
        if self._stream_msg is not None:
            partial = (self._stream_msg.get("content") or "").strip()
            if partial:
                self._stream_msg["content"] = partial
                self._stream_msg.pop("_streaming", None)
                self._layout_message(self._stream_msg)
                self._persist_stream_partial(partial)
            else:
                try:
                    self.messages.remove(self._stream_msg)
                except ValueError:
                    pass
        # Close out tool calls that were pending/awaiting confirmation so the
        # conversation history remains valid for the next prompt.
        existing_results = {
            m.get("tool_call_id")
            for m in self.messages
            if m.get("role") == "tool" and isinstance(m.get("tool_call_id"), str)
        }
        for index, call in enumerate(pending_calls):
            if not isinstance(call, dict):
                continue
            call_id = call.get("id")
            if not isinstance(call_id, str) or not call_id:
                call_id = f"call_{index}"
                call["id"] = call_id
            if call_id in existing_results:
                continue
            function = (
                call.get("function")
                if isinstance(call.get("function"), dict)
                else {}
            )
            name = (
                function.get("name")
                if isinstance(function.get("name"), str)
                else "tool"
            )
            self._append_tool_result(
                call_id, name, "Tool execution cancelled by user."
            )
            existing_results.add(call_id)
        self._pending_tool_calls = []
        self._pending_tool_index = 0
        self._pending_tool_diffs = {}
        self._confirm = None
        self._tool_running = False
        self._tool_running_name = ""
        self._agent_done = False
        self.busy = False
        self._reset_stream_state()
        if was_active:
            self._notice_message("Stopped")

    def _working_indicator(self) -> tuple[str, str] | None:
        if self._confirm is not None:
            return ("Waiting for confirmation...", DIM)
        if self.busy:
            if self._tool_running:
                name = self._tool_running_name or "tool"
                return (f"Running {name}...", ACCENT)
            if self._stream_text or self._stream_buffer:
                return ("Receiving response...", ACCENT)
            return ("DeepSeek is thinking...", ACCENT)
        if self._shell_running:
            return ("Running command...", GOLD)
        return None

    def _append_tool_result(
        self,
        call_id: str,
        name: str,
        content: str,
        extra: dict | None = None,
    ) -> None:
        if not isinstance(content, str) or not content:
            content = "(empty result)"
        kwargs = {"tool_call_id": call_id, "name": name}
        if extra:
            kwargs.update(extra)
        self._add_message("tool", content, **kwargs)

    def _process_next_tool_call(self) -> None:
        if self._pending_tool_index >= len(self._pending_tool_calls):
            self._pending_tool_calls = []
            self._pending_tool_index = 0
            self._start_agent_request()
            return
        call = self._pending_tool_calls[self._pending_tool_index]
        if not isinstance(call, dict):
            self._pending_tool_index += 1
            self._process_next_tool_call()
            return
        call_id = call.get("id")
        if not isinstance(call_id, str) or not call_id:
            call_id = f"call_{self._pending_tool_index}"
            call["id"] = call_id
        function = call.get("function") if isinstance(call.get("function"), dict) else {}
        name = function.get("name") if isinstance(function.get("name"), str) else ""
        raw_args = function.get("arguments", "{}")
        args, error = workspace_tools.parse_arguments(raw_args)
        if error or args is None:
            self._append_tool_result(call_id, name or "unknown", f"Error: {error}")
            self._pending_tool_index += 1
            self._process_next_tool_call()
            return
        if name not in workspace_tools.TOOL_NAMES:
            self._append_tool_result(
                call_id, name or "unknown", f"Error: unknown tool {name!r}."
            )
            self._pending_tool_index += 1
            self._process_next_tool_call()
            return
        if name == "write_file":
            entries = workspace_tools.write_file_diff(
                self.workspace, args.get("path"), args.get("content")
            )
            call["_pending_diff"] = entries
            self._pending_tool_diffs[call_id] = entries
        if workspace_tools.tool_requires_confirmation(name):
            if self.confirm_mode == "once" and self.session.get("code_confirmed"):
                self._start_tool_execution(call_id, name, args)
                return
            self._confirm = {
                "call_id": call_id,
                "name": name,
                "args": args,
                "preview": workspace_tools.confirmation_preview(
                    name, args, workspace=self.workspace
                ),
                "session_prompt": self.confirm_mode == "once",
            }
            return
        self._start_tool_execution(call_id, name, args)

    def _start_tool_execution(self, call_id: str, name: str, args: dict) -> None:
        self._tool_running = True
        self._tool_running_name = name
        workspace = self.workspace
        cancel_event = threading.Event()
        self._tool_cancel_event = cancel_event
        with self._lock:
            token = self._request_seq

        def worker() -> None:
            try:
                content = workspace_tools.execute_tool(
                    name, args, workspace, cancel_event=cancel_event
                )
            except Exception as exc:  # noqa: BLE001 - keep tool errors textual
                content = f"Error: {exc}"
            with self._lock:
                if token == self._request_seq:
                    self._tool_result = (call_id, name, content)

        threading.Thread(target=worker, daemon=True).start()

    def _resolve_confirmation(self, allowed: bool) -> None:
        confirm = self._confirm
        if confirm is None:
            return
        self._confirm = None
        call_id = confirm["call_id"]
        name = confirm["name"]
        args = confirm["args"]
        if allowed:
            if (
                self.confirm_mode == "once"
                and workspace_tools.tool_requires_confirmation(name)
                and not self.session.get("code_confirmed")
            ):
                now = time.time()
                self.session["code_confirmed"] = True
                self.session["updated"] = now
                self.entry["updated"] = now
                workspace_store.save_store(self.store)
            self._start_tool_execution(call_id, name, args)
        else:
            self._pending_tool_diffs.pop(call_id, None)
            self._append_tool_result(
                call_id, name, "Tool execution denied by the user."
            )
            self._pending_tool_index += 1
            self._process_next_tool_call()

    def _handle_confirm_event(self, event) -> bool:
        if event.type == pygame.KEYDOWN:
            mod = getattr(event, "mod", 0)
            if event.key == pygame.K_c and (mod & pygame.KMOD_CTRL):
                self._cancel_agent()
                return False
            if event.key in (
                pygame.K_RETURN,
                pygame.K_KP_ENTER,
                pygame.K_y,
            ):
                self._resolve_confirmation(True)
            elif event.key in (pygame.K_ESCAPE, pygame.K_n):
                self._resolve_confirmation(False)
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._confirm_allow_rect.collidepoint(event.pos):
                self._resolve_confirmation(True)
            elif self._confirm_deny_rect.collidepoint(event.pos):
                self._resolve_confirmation(False)
        return False

    # --- shell commands ---
    def _run_shell(self, command: str) -> None:
        if self._shell_running:
            return
        shell_msg = self._add_message("shell", command, persist=True)
        out_msg = {"role": "output", "content": "", "_lines": [""]}
        self.messages.append(out_msg)
        self._shell_output_msg = out_msg
        self._shell_output_chars = 0
        self._scroll_anchor_msg = None
        self._anchor_screen_y = 0.0
        self._min_scroll_max = 0.0
        self._follow_bottom = True
        self._agent_done = False
        with self._shell_lock:
            self._shell_pending_lines = []
            self._shell_done = None
            self._shell_proc = None
        self._shell_running = True

        shell_bin = "/bin/bash" if os.path.exists("/bin/bash") else "/bin/sh"
        env = os.environ.copy()
        env.setdefault("PAGER", "cat")
        env.setdefault("GIT_PAGER", "cat")
        env["TERM"] = "dumb"

        def worker() -> None:
            code: int | None = None
            error_text = ""
            proc = None
            try:
                proc = subprocess.Popen(
                    [shell_bin, "-c", command],
                    cwd=self.workspace,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    errors="replace",
                    bufsize=1,
                    start_new_session=True,
                    env=env,
                )
                with self._shell_lock:
                    self._shell_proc = proc
                if proc.stdout is not None:
                    for raw_line in proc.stdout:
                        line = _strip_ansi(raw_line.rstrip("\n"))
                        with self._shell_lock:
                            self._shell_pending_lines.append(line)
                code = proc.wait()
            except Exception as exc:  # noqa: BLE001 - subprocess errors vary
                error_text = str(exc)
                code = -1
            finally:
                with self._shell_lock:
                    if self._shell_proc is proc:
                        self._shell_proc = None
                    self._shell_done = (code, error_text)

        self._shell_thread = threading.Thread(target=worker, daemon=True)
        self._shell_thread.start()

    def _drain_shell_updates(self) -> None:
        with self._shell_lock:
            lines = self._shell_pending_lines
            self._shell_pending_lines = []
            done = self._shell_done
            self._shell_done = None
        out_msg = self._shell_output_msg
        if lines and out_msg is not None:
            addition = "\n".join(lines)
            if addition:
                current = out_msg["content"]
                if self._shell_output_chars >= MAX_SHELL_OUTPUT_CHARS:
                    pass
                else:
                    remaining = MAX_SHELL_OUTPUT_CHARS - self._shell_output_chars
                    piece = addition[:remaining]
                    if len(piece) < len(addition):
                        piece += "\n… output truncated"
                    out_msg["content"] = (current + ("\n" if current else "") + piece)
                    self._shell_output_chars = len(out_msg["content"])
                    self._layout_message(out_msg)
        if done is not None:
            code, error_text = done
            self._shell_running = False
            if out_msg is not None:
                if error_text:
                    current = out_msg["content"]
                    out_msg["content"] = (
                        current + ("\n" if current else "") + f"[error] {error_text}"
                    )
                    self._layout_message(out_msg)
                if code not in (0, None):
                    current = out_msg["content"]
                    out_msg["content"] = (
                        current + ("\n" if current else "") + f"[exit code {code}]"
                    )
                    self._layout_message(out_msg)
                if out_msg["content"].strip():
                    entry_msg = {"role": "output", "content": out_msg["content"]}
                    self.session.setdefault("messages", []).append(entry_msg)
                    out_msg["_entry_msg"] = entry_msg
                else:
                    try:
                        self.messages.remove(out_msg)
                    except ValueError:
                        pass
                now = time.time()
                self.session["updated"] = now
                self.entry["updated"] = now
                workspace_store.save_store(self.store)
            self._shell_output_msg = None
            self._shell_thread = None
            self._shell_proc = None

    def _cancel_shell(self, wait: bool = False) -> None:
        with self._shell_lock:
            proc = self._shell_proc
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except (OSError, ProcessLookupError):
                try:
                    proc.terminate()
                except OSError:
                    pass
        if wait and self._shell_thread is not None:
            self._shell_thread.join(timeout=1.0)
            with self._shell_lock:
                proc = self._shell_proc
            if proc is not None and proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except (OSError, ProcessLookupError):
                    try:
                        proc.kill()
                    except OSError:
                        pass
                self._shell_thread.join(timeout=1.0)

    # --- workspace picker ---
    @staticmethod
    def _format_size(size: int) -> str:
        try:
            value = max(0, int(size))
        except (TypeError, ValueError):
            value = 0
        if value < 1024:
            return f"{value} B"
        if value < 1024 * 1024:
            return f"{value / 1024:.1f} KB"
        if value < 1024 * 1024 * 1024:
            return f"{value / (1024 * 1024):.1f} MB"
        return f"{value / (1024 * 1024 * 1024):.1f} GB"

    def _rebuild_picker(self) -> None:
        rows: list[dict] = []
        browse = Path(self.picker_dir)
        rows.append(
            {
                "kind": "use",
                "label": f"Use this folder: {self.picker_dir}",
                "path": self.picker_dir,
            }
        )
        rows.append(
            {
                "kind": "new_folder",
                "label": f"+ New folder in {self.picker_dir}",
                "path": self.picker_dir,
            }
        )
        for recent in self.store.get("recent_workspaces", []):
            if recent == self.picker_dir:
                continue
            if Path(recent).is_dir():
                rows.append(
                    {"kind": "recent", "label": f"★ {recent}", "path": recent}
                )
        try:
            if browse.parent != browse:
                rows.append(
                    {
                        "kind": "enter",
                        "label": f"..  (up one level: {browse.parent})",
                        "path": str(browse.parent),
                    }
                )
        except OSError:
            pass
        dirs: list[str] = []
        files: list[tuple[str, int]] = []
        try:
            for child in os.scandir(self.picker_dir):
                try:
                    if child.is_dir(follow_symlinks=True):
                        dirs.append(child.name)
                    else:
                        try:
                            size = child.stat().st_size
                        except OSError:
                            size = 0
                        files.append((child.name, size))
                except OSError:
                    continue
            dirs.sort(key=str.lower)
            files.sort(key=lambda item: item[0].lower())
        except OSError as exc:
            self.picker_message = f"Cannot read folder: {exc}"
        for name in dirs:
            rows.append(
                {
                    "kind": "enter",
                    "label": f"▸ {name}/",
                    "path": os.path.join(self.picker_dir, name),
                }
            )
        for name, size in files:
            rows.append(
                {
                    "kind": "file",
                    "label": f"  {name}  ({self._format_size(size)})",
                    "path": os.path.join(self.picker_dir, name),
                }
            )
        self._picker_entries = rows
        if rows:
            self.picker_selected = max(0, min(len(rows) - 1, self.picker_selected))
        else:
            self.picker_selected = 0
        self.picker_scroll = max(
            0, min(self.picker_scroll, max(0, len(rows) - self._picker_visible))
        )

    def _open_picker(self) -> None:
        self.picker_open = True
        self.picker_dir = self.workspace
        self.picker_path_text = ""
        self.picker_mode = "browse"
        self.picker_new_name = ""
        self.picker_selected = 0
        self.picker_scroll = 0
        self.picker_message = ""
        self._picker_rows = []
        self._rebuild_picker()

    def _close_picker(self) -> None:
        self.picker_open = False
        self.picker_path_text = ""
        self.picker_mode = "browse"
        self.picker_new_name = ""
        self.picker_message = ""
        self._picker_rows = []

    def _select_workspace(self, path: str) -> bool:
        normalized = workspace_store.normalize_workspace(path)
        if normalized is None:
            self.picker_message = f"Not a directory: {path}"
            return False
        if normalized == self.workspace:
            self._close_picker()
            return True
        # Flush/cancel anything running for the old workspace.
        self._cancel_pending()
        if self._shell_running or self._shell_output_msg is not None:
            self._cancel_shell(wait=True)
            self._drain_shell_updates()
        self.workspace = normalized
        self._load_workspace_entry()
        self._close_picker()
        self._update_button_rects()
        self._notice_message(f"Workspace: {self._display_path(self.workspace)}")
        return True

    def _start_new_folder_mode(self) -> None:
        self.picker_mode = "new_folder"
        self.picker_new_name = ""
        self.picker_message = ""

    def _create_new_folder(self) -> None:
        name = self.picker_new_name.strip()
        if not name:
            self.picker_message = "Enter a folder name."
            return
        if any(sep in name for sep in ("/", "\\")) or name in (".", ".."):
            self.picker_message = "Invalid folder name."
            return
        target = Path(self.picker_dir) / name
        if target.exists():
            self.picker_message = f"Folder already exists: {name}"
            return
        try:
            target.mkdir()
        except OSError as exc:
            self.picker_message = f"Could not create folder: {exc}"
            return
        resolved = str(target.resolve())
        self.picker_mode = "browse"
        self.picker_new_name = ""
        self.picker_dir = resolved
        self.picker_path_text = ""
        self.picker_selected = 0
        self.picker_scroll = 0
        self.picker_message = f"Created folder: {name}"
        self._rebuild_picker()

    def _insert_file_reference(self, full_path: str) -> None:
        try:
            root = Path(self.workspace).resolve()
            rel = Path(full_path).resolve().relative_to(root).as_posix()
        except (OSError, ValueError):
            self.picker_message = (
                "Choose this folder as the workspace before inserting files."
            )
            return
        if self.mode == "shell":
            ref = shlex.quote(rel)
        else:
            ref = f"@{rel}"
        if self.input_text and not self.input_text.endswith((" ", "\t", "\n")):
            self.input_text += " "
        room = self.MAX_INPUT_LEN - len(self.input_text)
        if room <= 0:
            self.picker_message = "Prompt is full."
            return
        self.input_text += ref[:room]
        self._close_picker()
        self._notice_message(f"Inserted {ref}")

    def _activate_picker_row(self, row: dict) -> None:
        kind = row.get("kind")
        path = row.get("path", "")
        if kind in ("use", "recent"):
            self._select_workspace(path)
        elif kind == "new_folder":
            self._start_new_folder_mode()
        elif kind == "file":
            self._insert_file_reference(path)
        elif kind == "enter":
            if Path(path).is_dir():
                self.picker_dir = path
                self.picker_path_text = ""
                self.picker_selected = 0
                self.picker_scroll = 0
                self.picker_message = ""
                self._rebuild_picker()
            else:
                self.picker_message = f"Not a directory: {path}"

    def _commit_picker_path(self) -> None:
        text = self.picker_path_text.strip()
        if not text:
            if self._picker_entries:
                self._activate_picker_row(self._picker_entries[self.picker_selected])
            return
        candidate = Path(text).expanduser()
        if not candidate.is_absolute():
            candidate = Path(self.picker_dir) / candidate
        self._select_workspace(str(candidate))

    def _handle_picker_event(self, event) -> bool:
        if self.picker_mode == "new_folder":
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.picker_mode = "browse"
                    self.picker_new_name = ""
                    self.picker_message = ""
                    return False
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self._create_new_folder()
                    return False
                if event.key == pygame.K_BACKSPACE:
                    self.picker_new_name = self.picker_new_name[:-1]
                    return False
                mod = getattr(event, "mod", 0)
                if event.key == pygame.K_v and mod & pygame.KMOD_CTRL:
                    clip = self._read_clipboard()
                    if clip:
                        clean = "".join(
                            c if c.isprintable() and c not in "\r\n" else " "
                            for c in clip
                        )
                        self.picker_new_name = (
                            self.picker_new_name + clean[:200]
                        )[:200]
                    return False
                if event.unicode:
                    ch = event.unicode
                    if ch == "\x15":
                        self.picker_new_name = ""
                    elif (
                        ch.isprintable()
                        and ch not in ("\n", "\r", "\t")
                        and len(self.picker_new_name) < 200
                    ):
                        self.picker_new_name += ch
                return False
            if (
                event.type == pygame.MOUSEBUTTONDOWN
                and event.button == 1
                and not self._picker_panel.collidepoint(event.pos)
            ):
                self._close_picker()
            return False

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self._close_picker()
                return False
            if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
                self._commit_picker_path()
                return False
            if event.key == pygame.K_BACKSPACE:
                self.picker_path_text = self.picker_path_text[:-1]
                return False
            if event.key == pygame.K_UP:
                if self._picker_entries:
                    self.picker_selected = (self.picker_selected - 1) % len(
                        self._picker_entries
                    )
                    self._ensure_picker_visible()
                return False
            if event.key == pygame.K_DOWN:
                if self._picker_entries:
                    self.picker_selected = (self.picker_selected + 1) % len(
                        self._picker_entries
                    )
                    self._ensure_picker_visible()
                return False
            if event.key == pygame.K_PAGEUP:
                self.picker_selected = max(0, self.picker_selected - self._picker_visible)
                self._picker_scroll = max(
                    0, self._picker_scroll - self._picker_visible
                )
                self._ensure_picker_visible()
                return False
            if event.key == pygame.K_PAGEDOWN:
                if self._picker_entries:
                    self.picker_selected = min(
                        len(self._picker_entries) - 1,
                        self.picker_selected + self._picker_visible,
                    )
                self._ensure_picker_visible()
                return False
            mod = getattr(event, "mod", 0)
            if event.key == pygame.K_n and mod & pygame.KMOD_CTRL:
                self._start_new_folder_mode()
                return False
            if event.key == pygame.K_v and mod & pygame.KMOD_CTRL:
                clip = self._read_clipboard()
                if clip:
                    clean = "".join(
                        c for c in clip if c.isprintable() and c not in "\r\n"
                    )
                    self.picker_path_text += clean[:400]
                return False
            if event.unicode:
                ch = event.unicode
                if ch == "\x15":
                    self.picker_path_text = ""
                elif ch.isprintable() and ch not in ("\n", "\r", "\t") and len(self.picker_path_text) < 400:
                    self.picker_path_text += ch
            return False

        if event.type == getattr(pygame, "MOUSEWHEEL", -1):
            if getattr(event, "y", 0):
                delta = -int(event.y)
                if delta > 0:
                    self.picker_selected = min(
                        max(0, len(self._picker_entries) - 1),
                        self.picker_selected + delta,
                    )
                else:
                    self.picker_selected = max(0, self.picker_selected + delta)
                self._ensure_picker_visible()
            return False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, index in self._picker_rows:
                if rect.collidepoint(event.pos):
                    if 0 <= index < len(self._picker_entries):
                        self.picker_selected = index
                        self._activate_picker_row(self._picker_entries[index])
                    return False
            if not self._picker_panel.collidepoint(event.pos):
                self._close_picker()
            return False
        return False

    def _ensure_picker_visible(self) -> None:
        visible = max(1, self._picker_visible)
        if self.picker_selected < self.picker_scroll:
            self.picker_scroll = self.picker_selected
        elif self.picker_selected >= self.picker_scroll + visible:
            self.picker_scroll = self.picker_selected - visible + 1

    def _read_clipboard(self, primary: bool = False) -> str | None:
        return clipboard.read_clipboard(primary=primary)

    def _paste_text(self, text: str) -> int:
        if not text:
            return 0
        cleaned = []
        for ch in text:
            if ch in "\r\n\t":
                cleaned.append(" ")
            elif ch.isprintable():
                cleaned.append(ch)
        clean = "".join(cleaned)
        if not clean:
            return 0
        room = max(0, self.MAX_INPUT_LEN - len(self.input_text))
        if room <= 0:
            return 0
        pasted = clean[:room]
        self.input_text += pasted
        self.history_index = len(self.history)
        return len(pasted)

    def _selection_bounds(self):
        if self._selection_start is None or self._selection_end is None:
            return None
        start, end = self._selection_start, self._selection_end
        if start > end:
            start, end = end, start
        return start, end

    def _point_to_line_pos(self, x: int, y: int):
        lines = self._transcript_lines
        if not lines:
            return None
        idx = 0
        for i, entry in enumerate(lines):
            if y >= entry["y"]:
                idx = i
            else:
                break
        text = lines[idx]["text"]
        if y > lines[-1]["y"] + self.line_h:
            return (len(lines) - 1, len(lines[-1]["text"]))
        col = int((x - self.text_x) // self.char_w)
        col = max(0, min(len(text), col))
        return (idx, col)

    def _start_selection(self, pos) -> None:
        point = self._point_to_line_pos(*pos)
        if point is None:
            return
        self._selecting = True
        self._selection_start = point
        self._selection_end = point
        self._selection_click_pos = pos

    def _update_selection(self, pos) -> None:
        if not self._selecting:
            return
        point = self._point_to_line_pos(*pos)
        if point is not None:
            self._selection_end = point

    def _selected_text(self) -> str:
        bounds = self._selection_bounds()
        if bounds is None or not self._transcript_lines:
            return ""
        (sl, sc), (el, ec) = bounds
        lines = self._transcript_lines
        sl = max(0, min(len(lines) - 1, sl))
        el = max(0, min(len(lines) - 1, el))
        if sl == el:
            return lines[sl]["text"][sc:ec]
        parts = [lines[sl]["text"][sc:]]
        for idx in range(sl + 1, el):
            parts.append(lines[idx]["text"])
        parts.append(lines[el]["text"][:ec])
        return "\n".join(parts)

    def _toggle_tool_expansion(self, msg: dict) -> None:
        old_blocks = self._build_blocks()
        old_offset = self._resolve_scroll_offset(old_blocks)
        old_y = self._message_y(old_blocks, msg)
        msg["_expanded"] = not bool(msg.get("_expanded"))
        new_blocks = self._build_blocks()
        new_y = self._message_y(new_blocks, msg)
        if old_y is not None and new_y is not None:
            normal_max = max(
                0, self._content_height(new_blocks) - self._view_height()
            )
            new_offset = old_offset + (new_y - old_y)
            self.scroll_offset = max(0.0, min(float(normal_max), new_offset))
            self._follow_bottom = False
            self._scroll_anchor_msg = None
            self._anchor_screen_y = 0.0

    def _toggle_all_tool_expansion(self) -> None:
        tool_msgs = [
            msg for msg in self.messages if msg.get("role") == "tool"
        ]
        if not tool_msgs:
            return
        expand = any(not msg.get("_expanded") for msg in tool_msgs)
        for msg in tool_msgs:
            msg["_expanded"] = expand
        self._notice_message(
            "Tool output expanded" if expand else "Tool output collapsed"
        )

    def _finish_selection(self) -> None:
        if not self._selecting:
            return
        self._selecting = False
        bounds = self._selection_bounds()
        click_pos = self._selection_click_pos
        dragged = bounds is not None and bounds[0] != bounds[1]
        text = self._selected_text() if dragged else ""
        self._selection_start = None
        self._selection_end = None
        self._selection_click_pos = None
        if dragged and text and text.strip():
            if clipboard.write_clipboard(text):
                self._notice_message(f"Copied {len(text)} chars")
            else:
                self._notice_message("Clipboard write failed")
        elif not dragged and click_pos is not None:
            for rect, msg in self._tool_block_rects:
                if rect.collidepoint(click_pos):
                    self._toggle_tool_expansion(msg)
                    break

    def _copy_current_text(self) -> None:
        if self.input_text:
            if clipboard.write_clipboard(self.input_text):
                self._notice_message(f"Copied {len(self.input_text)} chars")
            else:
                self._notice_message("Clipboard write failed")
            return
        for msg in reversed(self.messages):
            if msg.get("role") == "assistant" and isinstance(msg.get("content"), str) and msg["content"].strip():
                content = msg["content"]
                if clipboard.write_clipboard(content):
                    self._notice_message(f"Copied {len(content)} chars")
                else:
                    self._notice_message("Clipboard write failed")
                return
        self._notice_message("Nothing to copy")

    # --- workspace sessions ---
    def _load_session_messages(self) -> None:
        self.messages = []
        for msg in self.session.get("messages", []) if self.session else []:
            role = msg.get("role")
            content = msg.get("content")
            if role not in (
                "user",
                "assistant",
                "shell",
                "output",
                "error",
                "system",
                "tool",
            ):
                continue
            if not isinstance(content, str):
                continue
            extra = {}
            if role == "assistant" and isinstance(msg.get("tool_calls"), list):
                extra["tool_calls"] = msg["tool_calls"]
            if role == "tool":
                extra["tool_call_id"] = msg.get("tool_call_id", "")
                extra["name"] = msg.get("name", "")
                if isinstance(msg.get("write_diff"), list):
                    extra["write_diff"] = msg["write_diff"]
            if content or extra.get("tool_calls"):
                self._add_message(role, content, persist=False, **extra)

    def _new_session(self) -> None:
        self._cancel_pending()
        if self._shell_running or self._shell_output_msg is not None:
            self._cancel_shell(wait=True)
            self._drain_shell_updates()
        self.session = workspace_store.create_session(
            self.store, self.workspace
        )
        self.entry = workspace_store.get_entry(self.store, self.workspace)
        self.session = workspace_store.get_active_session(self.entry)
        self.messages = []
        self.input_text = ""
        self._agent_done = False
        self._confirm = None
        self._close_sessions_overlay()
        self._reset_scroll(False)
        self._notice_message("Started a new session")

    def _resume_session(self, session_id: str) -> None:
        if self.session is not None and session_id == self.session.get("id"):
            self._close_sessions_overlay()
            return
        self._cancel_pending()
        if self._shell_running or self._shell_output_msg is not None:
            self._cancel_shell(wait=True)
            self._drain_shell_updates()
        session = workspace_store.set_active_session(
            self.store, self.workspace, session_id
        )
        if session is None:
            return
        self.session = session
        self.entry = workspace_store.get_entry(self.store, self.workspace)
        self._load_session_messages()
        self.input_text = ""
        self._agent_done = False
        self._confirm = None
        self._close_sessions_overlay()
        self._reset_scroll(True)
        self._notice_message(
            f"Loaded: {workspace_store.session_title(session)}"
        )

    def _open_sessions_overlay(self) -> None:
        self.session_overlay_open = True
        self._session_list_scroll = 0
        self._session_rows = []

    def _close_sessions_overlay(self) -> None:
        self.session_overlay_open = False
        self._session_rows = []

    def _scroll_sessions(self, delta: int) -> None:
        sessions = self.entry.get("sessions", []) if self.entry else []
        visible = max(1, self._session_visible_rows)
        max_scroll = max(0, len(sessions) - visible)
        self._session_list_scroll = max(
            0, min(max_scroll, self._session_list_scroll + int(delta))
        )

    def _handle_session_overlay_event(self, event) -> bool:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self._close_sessions_overlay()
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
                self._scroll_sessions(-int(event.y))
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, session_id in self._session_rows:
                if rect.collidepoint(event.pos):
                    self._resume_session(session_id)
                    return False
            if not self._session_overlay_panel.collidepoint(event.pos):
                self._close_sessions_overlay()
            return False
        return False

    # --- actions / commands ---
    def _notice_message(self, text: str, seconds: float = 2.5) -> None:
        self._notice = text
        self._notice_until = time.monotonic() + seconds

    def _cycle_model(self) -> None:
        model_ids = list(appconfig.MODEL_IDS)
        if self.model_id in model_ids:
            index = (model_ids.index(self.model_id) + 1) % len(model_ids)
        else:
            index = 0
        self.model_id = model_ids[index]
        cfg = appconfig.load_config()
        cfg["deepseek_workspace_model"] = self.model_id
        appconfig.save_config(cfg)
        self._update_button_rects()
        self._notice_message(f"Model: {get_model(self.model_id)['name']}")

    def _cycle_reasoning(self) -> None:
        modes = list(DEEPSEEK_THINKING_MODES)
        if self.thinking in modes:
            index = (modes.index(self.thinking) + 1) % len(modes)
        else:
            index = 0
        self.thinking = modes[index]
        cfg = appconfig.load_config()
        cfg["deepseek_workspace_thinking"] = self.thinking
        appconfig.save_config(cfg)
        self._update_button_rects()
        self._notice_message(
            f"Reasoning: {DEEPSEEK_THINKING_LABELS.get(self.thinking, self.thinking)}"
        )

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
        self._update_button_rects()
        self._notice_message(f"Theme: {ui_theme.theme_label(self.theme_id)}")

    def _toggle_mode(self) -> None:
        self.mode = "shell" if self.mode == "agent" else "agent"
        self.entry["mode"] = self.mode
        self.entry["updated"] = time.time()
        workspace_store.save_store(self.store)
        self._update_button_rects()
        self._notice_message(f"Mode: {self.mode.upper()}")

    def _handle_slash_command(self, text: str) -> bool:
        parts = text.split(None, 1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        if cmd in ("/help", "/?"):
            help_text = (
                "Commands:\n"
                "  /help       show this help\n"
                "  /new, /clear  start a new workspace session (old sessions stay saved)\n"
                "  /sessions   open saved session list\n"
                "  /mode       toggle AGENT / SHELL mode\n"
                "  /model [id] switch or show DeepSeek model (deepseek-flash, deepseek-v4-pro)\n"
                "  /reasoning [off|low|high|max]  show or set workspace reasoning\n"
                "  /confirm [once|every]  set code-change confirmation mode\n"
                "  /theme [default|black|light|comfort]  set color theme\n"
                "  /workspace, /files  open workspace picker and file browser\n"
                "  Ctrl+C      cancel a running agent request or shell command\n"
                "              (copies prompt/last reply when idle)\n"
                "  Ctrl+O      expand/collapse tool output (or click a tool result)\n"
                "  Ctrl+I      chatbot screensaver settings (or click IDLE)\n"
                "  Esc         exit workspace\n"
                "AGENT mode can use read-only tools directly; file edits and shell commands "
                "require confirmation. Tip: prefix a prompt with ! to run a shell command."
            )
            self._add_message("system", help_text)
            return True
        if cmd in ("/clear", "/new"):
            self._new_session()
            return True
        if cmd == "/sessions":
            self._open_sessions_overlay()
            return True
        if cmd == "/mode":
            self._toggle_mode()
            return True
        if cmd == "/model":
            if arg:
                candidate = normalize_model_id(arg)
                if candidate != arg.strip() and arg.strip() not in appconfig.MODEL_IDS:
                    self._add_message("error", f"Unknown model: {arg}")
                    return True
                self.model_id = candidate
                cfg = appconfig.load_config()
                cfg["deepseek_workspace_model"] = self.model_id
                appconfig.save_config(cfg)
                self._update_button_rects()
                self._notice_message(f"Model: {get_model(self.model_id)['name']}")
            else:
                self._cycle_model()
            return True
        if cmd in ("/reasoning", "/think"):
            if arg:
                value = arg.strip().lower()
                if value not in DEEPSEEK_THINKING_MODES:
                    self._add_message(
                        "error",
                        f"Unknown reasoning level: {arg} (use off, low, high, max)",
                    )
                    return True
                self.thinking = value
                cfg = appconfig.load_config()
                cfg["deepseek_workspace_thinking"] = self.thinking
                appconfig.save_config(cfg)
                self._update_button_rects()
                self._notice_message(
                    f"Reasoning: {DEEPSEEK_THINKING_LABELS.get(self.thinking, self.thinking)}"
                )
            else:
                self._cycle_reasoning()
            return True
        if cmd == "/confirm":
            if arg:
                value = arg.strip().lower()
                if value not in appconfig.WORKSPACE_CONFIRM_MODES:
                    self._add_message(
                        "error", f"Unknown confirm mode: {arg} (use once or every)"
                    )
                    return True
                self.confirm_mode = value
            else:
                modes = list(appconfig.WORKSPACE_CONFIRM_MODES)
                index = (modes.index(self.confirm_mode) + 1) % len(modes) if self.confirm_mode in modes else 0
                self.confirm_mode = modes[index]
            cfg = appconfig.load_config()
            cfg["deepseek_workspace_confirm"] = self.confirm_mode
            appconfig.save_config(cfg)
            self._notice_message(
                f"Confirm: {appconfig.WORKSPACE_CONFIRM_LABELS.get(self.confirm_mode, self.confirm_mode)}"
            )
            return True
        if cmd == "/theme":
            if arg:
                value = arg.strip().lower()
                if value not in ui_theme.THEME_IDS:
                    self._add_message(
                        "error",
                        f"Unknown theme: {arg} (use default, black, light, comfort)",
                    )
                    return True
                self.theme_id = value
                apply_theme(self.theme_id)
                cfg = appconfig.load_config()
                cfg["deepseek_theme"] = self.theme_id
                appconfig.save_config(cfg)
                self.bg = self._build_background()
                self._update_button_rects()
                self._notice_message(
                    f"Theme: {ui_theme.theme_label(self.theme_id)}"
                )
            else:
                self._cycle_theme()
            return True
        if cmd in ("/workspace", "/files"):
            self._open_picker()
            return True
        return False

    def _submit(self) -> None:
        text = self.input_text.strip()
        if not text:
            return
        if text.startswith("/") and self._handle_slash_command(text):
            self.input_text = ""
            self.history_index = len(self.history)
            return
        in_shell_mode = self.mode == "shell"
        bang_command = text.startswith("!")
        if bang_command or in_shell_mode:
            if self._shell_running:
                self._notice_message("A command is still running (Ctrl+C to cancel)")
                return
            command = text[1:].lstrip() if bang_command else text
            if not command:
                return
            self.input_text = ""
            self._record_history(text)
            self._run_shell(command)
            return
        if self.busy:
            self._notice_message("Wait for the current response to finish")
            return
        if not self.api_key:
            self._add_message(
                "error",
                "DeepSeek API key is not configured. Run 'system-screensaver settings' to add one.",
            )
            return
        self.input_text = ""
        self._record_history(text)
        self._add_message("user", text)
        self._scroll_anchor_msg = None
        self._anchor_screen_y = 0.0
        self._min_scroll_max = 0.0
        self._follow_bottom = True
        self._agent_done = False
        self._agent_turns = 0
        self._pending_tool_calls = []
        self._pending_tool_index = 0
        self._confirm = None
        self._start_agent_request()

    def _record_history(self, text: str) -> None:
        history = workspace_store.append_history(self.store, self.workspace, text)
        self.history = list(history)
        self.history_index = len(self.history)
        self.history_draft = ""

    def _history_up(self) -> None:
        if not self.history:
            return
        if self.history_index == len(self.history):
            self.history_draft = self.input_text
        if self.history_index > 0:
            self.history_index -= 1
            self.input_text = self.history[self.history_index]

    def _history_down(self) -> None:
        if not self.history:
            return
        if self.history_index < len(self.history):
            self.history_index += 1
            if self.history_index == len(self.history):
                self.input_text = self.history_draft
            else:
                self.input_text = self.history[self.history_index]

    # --- saver loop interface ---
    def handle_event(self, event) -> bool:
        if self._idle_settings.open:
            return self._idle_settings.handle_event(event)
        if self._confirm is not None:
            return self._handle_confirm_event(event)
        if self.picker_open:
            return self._handle_picker_event(event)
        if self.session_overlay_open:
            return self._handle_session_overlay_event(event)

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return True
            mod = getattr(event, "mod", 0)
            if event.key == pygame.K_i and (mod & pygame.KMOD_CTRL):
                self._idle_settings.open_overlay()
                return False
            if event.key == pygame.K_c and (mod & pygame.KMOD_CTRL):
                if self._shell_running:
                    self._cancel_shell(wait=False)
                elif self.busy or self._tool_running or self._confirm is not None:
                    self._cancel_agent()
                else:
                    self._copy_current_text()
                return False
            if event.key == pygame.K_o and (mod & pygame.KMOD_CTRL):
                self._toggle_all_tool_expansion()
                return False
            if (event.key == pygame.K_v and (mod & pygame.KMOD_CTRL)) or event.unicode == "\x16":
                clip = self._read_clipboard()
                if clip:
                    count = self._paste_text(clip)
                    if count:
                        self._notice_message(f"Pasted {count} chars")
                    else:
                        self._notice_message("Nothing to paste")
                else:
                    self._notice_message("Clipboard is empty")
                return False
            if event.key == pygame.K_UP:
                self._history_up()
                return False
            if event.key == pygame.K_DOWN:
                self._history_down()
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
                self.input_text = self.input_text[:-1]
                self.history_index = len(self.history)
                return False
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._submit()
                return False
            if event.unicode:
                ch = event.unicode
                if ch == "\x15":
                    self.input_text = ""
                elif ch.isprintable() and ch not in ("\n", "\r", "\t"):
                    if len(self.input_text) < self.MAX_INPUT_LEN:
                        self.input_text += ch
                    self.history_index = len(self.history)
            return False

        if event.type == getattr(pygame, "MOUSEWHEEL", -1):
            if getattr(event, "y", 0):
                self._scroll_by(event.y * self._arrow_step())
            return False

        if event.type == pygame.MOUSEMOTION:
            if self._selecting:
                self._update_selection(event.pos)
                return False
            return False

        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self._selecting:
                self._finish_selection()
                return False
            return False

        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button in (2, 3) and self.input_rect.collidepoint(event.pos):
                clip = self._read_clipboard(primary=(event.button == 2))
                if clip:
                    count = self._paste_text(clip)
                    if count:
                        self._notice_message(f"Pasted {count} chars")
                    else:
                        self._notice_message("Paste limit reached")
                else:
                    self._notice_message("Clipboard is empty")
                return False
            if event.button == 1:
                if self.workspace_rect.collidepoint(event.pos):
                    self._open_picker()
                    return False
                if self.mode_rect.collidepoint(event.pos):
                    self._toggle_mode()
                    return False
                if self.model_rect.collidepoint(event.pos):
                    self._cycle_model()
                    return False
                if self.reasoning_rect.collidepoint(event.pos):
                    self._cycle_reasoning()
                    return False
                if self.theme_rect.collidepoint(event.pos):
                    self._cycle_theme()
                    return False
                if self.new_session_rect.collidepoint(event.pos):
                    self._new_session()
                    return False
                if self.sessions_rect.collidepoint(event.pos):
                    self._open_sessions_overlay()
                    return False
                if self.idle_rect.collidepoint(event.pos):
                    self._idle_settings.open_overlay()
                    return False
                if (
                    self.transcript_top <= event.pos[1] <= self.transcript_bottom
                    and self.margin_x <= event.pos[0] <= self.width - self.margin_x
                ):
                    self._start_selection(event.pos)
                    return False
        return False

    def update(self) -> None:
        self.time = time.monotonic() - self._started
        with self._lock:
            buffer = self._stream_buffer
            item = self._result
            self._result = None
            tool_item = self._tool_result
            self._tool_result = None
        if buffer != self._stream_text:
            self._apply_stream_buffer(buffer)
        if item is not None:
            seq, _kind, result = item
            if seq == self._request_seq:
                self._handle_agent_result(result)
        if tool_item is not None:
            self._tool_running = False
            self._tool_running_name = ""
            self._tool_cancel_event = None
            call_id, name, content = tool_item
            extra = {}
            if name == "write_file":
                diff_entries = self._pending_tool_diffs.pop(call_id, None)
                if diff_entries and content.startswith("Wrote "):
                    extra["write_diff"] = diff_entries
            self._append_tool_result(call_id, name, content, extra=extra)
            self._pending_tool_index += 1
            self._process_next_tool_call()
        self._drain_shell_updates()

    def shutdown(self) -> None:
        self._confirm = None
        self._cancel_pending()
        if self._shell_running or self._shell_output_msg is not None:
            self._cancel_shell(wait=True)
            self._drain_shell_updates()
        workspace_store.save_store(self.store)

    # --- drawing helpers ---
    def _draw_button(self, surface, rect: pygame.Rect, label: str) -> None:
        radius = max(5, int(8 * self.scale))
        pygame.draw.rect(surface, BTN_BG, rect, border_radius=radius)
        pygame.draw.rect(
            surface, LINE, rect, max(1, int(1 * self.scale)), border_radius=radius
        )
        if self.button_font is not None:
            rendered = self.button_font.render(label, True, TEXT)
            surface.blit(rendered, rendered.get_rect(center=rect.center))

    def _display_path(self, path: str) -> str:
        home = str(Path.home())
        if path == home:
            return "~"
        if path.startswith(home + "/"):
            return "~" + path[len(home) :]
        return path

    def _truncate(self, text: str, font, max_w: int) -> str:
        if font is None or font.size(text)[0] <= max_w:
            return text
        if len(text) > 4:
            return "…" + text[-max(1, len(text) - 4) :]
        return text

    def _draw_header(self, surface) -> None:
        if self.header_font is not None:
            rendered = self.header_font.render("DEEPSEEK WORKSPACE", True, ACCENT)
            surface.blit(rendered, (self.margin_x, self.header_top))
        self._draw_button(surface, self.workspace_rect, "WORKSPACE")
        self._draw_button(surface, self.mode_rect, f"MODE: {self.mode.upper()}")
        self._draw_button(
            surface, self.model_rect, f"MODEL: {model_short(self.model_id)}"
        )
        self._draw_button(
            surface,
            self.reasoning_rect,
            f"REASON: {DEEPSEEK_THINKING_LABELS.get(self.thinking, 'Off').upper()}",
        )
        # Row 2: workspace path, theme selector, context usage.
        model = get_model(self.model_id)
        context_tokens = int(self.session.get("context_tokens", 0) or 0) if self.session else 0
        context_window = int(model.get("context_window", 1_000_000))
        pct = (context_tokens / context_window * 100.0) if context_window else 0.0
        pct_text = f"{pct:.1f}%" if pct < 10 else f"{pct:.0f}%"
        ctx_text = (
            f"CTX {format_tokens(context_tokens)}/{format_tokens(context_window)}"
            f" ({pct_text})"
        )
        if self.mono_small is not None:
            ctx_surf = self.mono_small.render(ctx_text, True, DIM)
            ctx_y = self.row2_y + (self.row2_h - ctx_surf.get_height()) // 2
            surface.blit(
                ctx_surf,
                (
                    self.width - self.margin_x - ctx_surf.get_width(),
                    ctx_y,
                ),
            )
        if self.path_font is not None:
            max_w = max(
                40,
                self.idle_rect.x
                - max(8, int(12 * self.scale))
                - self.margin_x,
            )
            path_text = self._truncate(
                self._display_path(self.workspace), self.path_font, max_w
            )
            rendered = self.path_font.render(path_text, True, TEXT)
            path_y = self.row2_y + (self.row2_h - rendered.get_height()) // 2
            surface.blit(rendered, (self.margin_x, path_y))
        self._draw_button(surface, self.idle_rect, "IDLE")
        self._draw_button(surface, self.new_session_rect, "NEW")
        self._draw_button(surface, self.sessions_rect, "SESSIONS")
        self._draw_button(
            surface,
            self.theme_rect,
            f"THEME: {ui_theme.theme_label(self.theme_id).upper()}",
        )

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

    def _block_style(self, role: str):
        if role == "user":
            return "›", ACCENT, USER_TEXT
        if role == "assistant" or role == "streaming":
            return "◆", ACCENT, ASSISTANT_TEXT
        if role == "narration":
            return "◆", DIM, NARRATION_TEXT
        if role == "shell":
            return "$", GOLD, SHELL_CMD_TEXT
        if role == "output":
            return " ", DIM, OUTPUT_TEXT
        if role == "error":
            return "!", ERROR_TEXT, ERROR_TEXT
        if role == "tool_call":
            return "→", GOLD, TOOL_CALL_TEXT
        if role == "tool":
            return "←", DIM, OUTPUT_TEXT
        if role == "working":
            return " ", ACCENT, DIM
        if role == "done":
            return "✓", DONE_FG, DONE_TEXT
        return "·", DIM, DIM

    @staticmethod
    def _tool_content_truncated(content: str) -> bool:
        return len(content.splitlines()) > 24 or len(content) > 2400

    def _tool_display_content(self, content: str, expanded: bool = False) -> str:
        if expanded:
            return content
        lines = content.splitlines()
        if len(lines) > 24 or len(content) > 2400:
            shown = "\n".join(lines[:24])
            if len(shown) > 2400:
                shown = shown[:2400]
            omitted = max(0, len(lines) - 24)
            if omitted:
                shown += f"\n… ({omitted} more lines)"
            else:
                shown += "\n… (result truncated in view)"
            return shown
        return content

    def _tool_diff_lines(self, name: str, args: dict) -> list[tuple[str, dict]]:
        if not isinstance(args, dict):
            return []
        if name == "edit_file":
            old_text = args.get("old_text")
            new_text = args.get("new_text")
            if not isinstance(old_text, str) or not isinstance(new_text, str):
                return []
            diff = list(
                difflib.unified_diff(
                    old_text.splitlines(),
                    new_text.splitlines(),
                    lineterm="",
                    n=2,
                )
            )
            out: list[tuple[str, dict]] = []
            for line in diff:
                if line.startswith("---") or line.startswith("+++"):
                    continue
                if line.startswith("@@"):
                    out.append((line, {"fg": DIM}))
                elif line.startswith("-"):
                    out.append((line, {"fg": DIFF_DEL_FG, "bg": DIFF_DEL_BG}))
                elif line.startswith("+"):
                    out.append((line, {"fg": DIFF_ADD_FG, "bg": DIFF_ADD_BG}))
                else:
                    out.append((line, {"fg": DIM}))
                if len(out) >= 18:
                    out.append(("… (diff truncated in view)", {"fg": DIM}))
                    break
            return out
        if name == "write_file":
            content = args.get("content")
            if not isinstance(content, str):
                return []
            content_lines = content.splitlines()
            if not content_lines:
                return [("+ (empty file)", {"fg": DIFF_ADD_FG, "bg": DIFF_ADD_BG})]
            out = [
                ("+ " + line, {"fg": DIFF_ADD_FG, "bg": DIFF_ADD_BG})
                for line in content_lines[:12]
            ]
            if len(content_lines) > 12:
                out.append(
                    (
                        f"… ({len(content_lines) - 12} more added lines)",
                        {"fg": DIM},
                    )
                )
            return out
        return []

    @staticmethod
    def _style_diff_entries(entries: list[dict]) -> list[tuple[str, dict]]:
        out: list[tuple[str, dict]] = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            text = entry.get("text", "")
            kind = entry.get("kind")
            if kind == "add":
                style = {"fg": DIFF_ADD_FG, "bg": DIFF_ADD_BG}
            elif kind == "del":
                style = {"fg": DIFF_DEL_FG, "bg": DIFF_DEL_BG}
            else:
                style = {"fg": DIM}
            out.append((text, style))
        return out

    def _build_blocks(self) -> list[dict]:
        blocks: list[dict] = []
        tool_results = {}
        for msg in self.messages:
            if msg.get("role") == "tool" and isinstance(msg.get("tool_call_id"), str):
                tool_results[msg["tool_call_id"]] = msg

        pad_panel = max(2, int(5 * self.scale))
        for msg in self.messages:
            role = msg.get("role", "assistant")
            if role == "assistant":
                tool_calls = msg.get("tool_calls")
                has_tool_calls = isinstance(tool_calls, list) and bool(tool_calls)
                content = msg.get("content", "")
                streaming = bool(msg.get("_streaming"))
                if content.strip() or streaming:
                    if has_tool_calls and content.strip():
                        blocks.append(
                            {
                                "msg": msg,
                                "lines": msg.get("_lines") or [""],
                                "role": "narration",
                                "italic": True,
                            }
                        )
                    else:
                        blocks.append(
                            {
                                "msg": msg,
                                "lines": msg.get("_lines") or [""],
                                "role": "streaming" if streaming else "assistant",
                            }
                        )
                if has_tool_calls:
                    for call in tool_calls:
                        if not isinstance(call, dict):
                            continue
                        function = (
                            call.get("function")
                            if isinstance(call.get("function"), dict)
                            else {}
                        )
                        name = (
                            function.get("name")
                            if isinstance(function.get("name"), str)
                            else ""
                        )
                        args, _error = workspace_tools.parse_arguments(
                            function.get("arguments", "{}")
                        )
                        if args is None:
                            summary = f"{name}(invalid arguments)"
                            args = {}
                        else:
                            summary = workspace_tools.summarize_tool_call(name, args)
                        lines = [summary]
                        line_styles = [{"fg": TOOL_CALL_TEXT}]
                        result_msg = tool_results.get(str(call.get("id", "")))
                        result_content = (
                            result_msg.get("content", "")
                            if isinstance(result_msg, dict)
                            else ""
                        )
                        success = isinstance(result_content, str) and (
                            result_content.startswith("Wrote ")
                            or result_content.startswith("Edited ")
                        )
                        diff_lines = []
                        if result_msg is None or success:
                            if name == "edit_file":
                                diff_lines = self._tool_diff_lines(name, args)
                            elif name == "write_file":
                                if result_msg is None:
                                    entries = call.get("_pending_diff")
                                    if not isinstance(entries, list):
                                        entries = workspace_tools.write_file_diff(
                                            self.workspace,
                                            args.get("path"),
                                            args.get("content"),
                                        )
                                        call["_pending_diff"] = entries
                                    diff_lines = self._style_diff_entries(entries)
                                else:
                                    stored = result_msg.get("write_diff")
                                    if isinstance(stored, list) and stored:
                                        diff_lines = self._style_diff_entries(stored)
                                    else:
                                        diff_lines = self._tool_diff_lines(name, args)
                        if diff_lines:
                            for text, style in diff_lines:
                                lines.append(text)
                                line_styles.append(style)
                        blocks.append(
                            {
                                "msg": msg,
                                "lines": lines,
                                "role": "tool_call",
                                "pad_y": pad_panel,
                                "bg": TOOL_CALL_BG,
                                "border": TOOL_CALL_BORDER,
                                "line_styles": line_styles,
                            }
                        )
            elif role == "tool":
                raw_content = msg.get("content", "") or "(empty result)"
                expanded = bool(msg.get("_expanded"))
                display = self._tool_display_content(raw_content, expanded)
                lines = self._wrap_terminal(display)
                line_styles = None
                if self._tool_content_truncated(raw_content):
                    hint = (
                        "Click or Ctrl+O to collapse"
                        if expanded
                        else "Click or Ctrl+O to expand"
                    )
                    lines.append(hint)
                    line_styles = [{} for _ in range(len(lines) - 1)] + [
                        {"fg": DIM}
                    ]
                blocks.append(
                    {
                        "msg": msg,
                        "lines": lines,
                        "line_styles": line_styles,
                        "role": "tool",
                        "pad_y": pad_panel,
                        "bg": TOOL_RESULT_BG,
                        "border": TOOL_RESULT_BORDER,
                    }
                )
            elif role == "user":
                blocks.append(
                    {
                        "msg": msg,
                        "lines": msg.get("_lines") or [""],
                        "role": "user",
                        "pad_y": pad_panel,
                        "bg": USER_BG,
                        "border": USER_BORDER,
                    }
                )
            elif role == "shell":
                blocks.append(
                    {
                        "msg": msg,
                        "lines": msg.get("_lines") or [""],
                        "role": "shell",
                        "pad_y": pad_panel,
                        "bg": SHELL_CMD_BG,
                        "border": SHELL_CMD_BORDER,
                    }
                )
            elif role == "output":
                blocks.append(
                    {
                        "msg": msg,
                        "lines": msg.get("_lines") or [""],
                        "role": "output",
                        "pad_y": max(2, int(3 * self.scale)),
                        "bg": SHELL_OUT_BG,
                    }
                )
            elif role == "error":
                blocks.append(
                    {
                        "msg": msg,
                        "lines": msg.get("_lines") or [""],
                        "role": "error",
                        "pad_y": pad_panel,
                        "bg": ERROR_BG,
                        "border": ERROR_BORDER,
                    }
                )
            else:
                blocks.append(
                    {
                        "msg": msg,
                        "lines": msg.get("_lines") or [""],
                        "role": role,
                    }
                )
        working = self._working_indicator()
        if working is not None:
            status_text, status_color = working
            spinner_frames = "|/-\\"
            spinner = spinner_frames[int(self.time * 8) % len(spinner_frames)]
            blocks.append(
                {
                    "msg": {"role": "working"},
                    "lines": [status_text],
                    "role": "working",
                    "gutter": spinner,
                    "gutter_color": status_color,
                    "text_color": DIM,
                    "italic": True,
                }
            )
        elif self._agent_done and not self._shell_running:
            blocks.append(
                {
                    "msg": {"role": "done"},
                    "lines": [self._agent_done_text],
                    "role": "done",
                    "gutter": "✓",
                    "gutter_color": DONE_FG,
                    "text_color": DONE_TEXT,
                }
            )
        return blocks

    def _draw_empty_state(self, surface) -> None:
        if self.mono is None:
            return
        paragraphs = [
            "Workspace ready.",
            "Type a prompt for DeepSeek, or click MODE to switch to SHELL and run commands.",
            "Use WORKSPACE (or /workspace) to choose another folder.",
            "↑/↓ history · PgUp/PgDn scroll · Enter send · Ctrl+C stop · Ctrl+O expand · Esc exit",
        ]
        lines: list[str] = []
        max_cols = max(20, (self.width - self.margin_x * 2) // self.char_w)
        for para in paragraphs:
            if len(para) <= max_cols:
                lines.append(para)
            else:
                current = ""
                for word in para.split():
                    cand = word if not current else f"{current} {word}"
                    if len(cand) <= max_cols:
                        current = cand
                    else:
                        if current:
                            lines.append(current)
                        current = word
                if current:
                    lines.append(current)
        y = self.transcript_top + max(16, self._view_height() // 4)
        for line in lines:
            rendered = self.mono.render(line, True, DIM)
            x = max(self.margin_x, (self.width - rendered.get_width()) // 2)
            surface.blit(rendered, (x, y))
            y += self.line_h + 2

    def _draw_transcript(self, surface) -> None:
        view_h = self._view_height()
        blocks = self._build_blocks()
        self._transcript_lines = []
        self._tool_block_rects = []
        if not blocks:
            self._draw_empty_state(surface)
            return
        total_h = self._content_height(blocks)
        normal_max = max(0, total_h - view_h)
        offset = self._resolve_scroll_offset(blocks)
        y = self.transcript_top - offset
        clip_rect = pygame.Rect(0, self.transcript_top, self.width, view_h)
        previous_clip = surface.get_clip()
        surface.set_clip(clip_rect)
        selection = self._selection_bounds()
        if self.mono is not None:
            panel_inset = max(2, int(4 * self.scale))
            panel_left = self.margin_x - panel_inset
            panel_width = self.width - 2 * self.margin_x + panel_inset * 2
            panel_radius = max(4, int(7 * self.scale))
            for block in blocks:
                lines = block["lines"]
                role = block["role"]
                block_h = self._block_height(block)
                if y + block_h >= self.transcript_top and y <= self.transcript_bottom:
                    gutter, gutter_color, text_color = self._block_style(role)
                    gutter = block.get("gutter", gutter)
                    gutter_color = block.get("gutter_color", gutter_color)
                    if block.get("text_color") is not None:
                        text_color = block["text_color"]
                    pad_y = int(block.get("pad_y", 0) or 0)
                    bg = block.get("bg")
                    border = block.get("border")
                    if bg is not None:
                        panel_rect = pygame.Rect(
                            panel_left, y, panel_width, block_h
                        )
                        pygame.draw.rect(
                            surface, bg, panel_rect, border_radius=panel_radius
                        )
                        if role == "tool":
                            self._tool_block_rects.append(
                                (panel_rect, block.get("msg"))
                            )
                    if border is not None:
                        panel_rect = pygame.Rect(
                            panel_left, y, panel_width, block_h
                        )
                        pygame.draw.rect(
                            surface,
                            border,
                            panel_rect,
                            max(1, int(1 * self.scale)),
                            border_radius=panel_radius,
                        )
                    italic = bool(block.get("italic")) or role == "narration"
                    font = (
                        self.mono_italic
                        if italic and self.mono_italic is not None
                        else self.mono
                    )
                    line_styles = block.get("line_styles")
                    text_y = y + pad_y
                    for i, line in enumerate(lines):
                        style = {}
                        if isinstance(line_styles, list) and i < len(line_styles):
                            style = line_styles[i] or {}
                        line_bg = style.get("bg")
                        if line_bg is not None:
                            pygame.draw.rect(
                                surface,
                                line_bg,
                                pygame.Rect(
                                    panel_left,
                                    text_y,
                                    panel_width,
                                    self.line_h,
                                ),
                            )
                        line_fg = style.get("fg", text_color)
                        line_no = len(self._transcript_lines)
                        self._transcript_lines.append({"y": text_y, "text": line})
                        if selection is not None:
                            (sl, sc), (el, ec) = selection
                            if sl <= line_no <= el:
                                col_start = sc if line_no == sl else 0
                                col_end = ec if line_no == el else len(line)
                                col_start = max(0, min(len(line), col_start))
                                col_end = max(0, min(len(line), col_end))
                                if col_end > col_start:
                                    highlight = pygame.Rect(
                                        self.text_x + col_start * self.char_w,
                                        text_y,
                                        (col_end - col_start) * self.char_w,
                                        self.line_h,
                                    )
                                    pygame.draw.rect(
                                        surface,
                                        SELECTION_PANEL_BG if line_bg is not None else SELECTION_BG,
                                        highlight,
                                    )
                        if i == 0 and gutter != " ":
                            rendered = self.mono.render(gutter, True, gutter_color)
                            surface.blit(rendered, (self.margin_x, text_y))
                        if line:
                            rendered = font.render(line, True, line_fg)
                            surface.blit(rendered, (self.text_x, text_y))
                        text_y += self.line_h
                    if (
                        role == "streaming"
                        and lines
                        and int(self.time * 2) % 2 == 0
                    ):
                        last_line = lines[-1]
                        cursor_x = self.text_x + self.mono.size(last_line)[0] + 2
                        cursor_y = y + pad_y + (len(lines) - 1) * self.line_h
                        pygame.draw.rect(
                            surface,
                            ACCENT,
                            pygame.Rect(
                                cursor_x,
                                cursor_y + 2,
                                max(2, int(2 * self.scale)),
                                max(4, self.mono.get_height() - 4),
                            ),
                        )
                y += block_h + self.gap

        if normal_max > 0:
            track_w = max(4, int(5 * self.scale))
            track_x = self.width - self.margin_x + max(4, int(8 * self.scale))
            track_rect = pygame.Rect(track_x, self.transcript_top, track_w, view_h)
            pygame.draw.rect(surface, SCROLL_TRACK, track_rect, border_radius=track_w // 2)
            thumb_h = max(24, int(view_h * view_h / total_h))
            thumb_h = min(view_h, thumb_h)
            travel = max(1, view_h - thumb_h)
            denom = max(float(normal_max), float(self._min_scroll_max))
            ratio = min(1.0, max(0.0, offset / denom)) if denom > 0 else 1.0
            thumb_y = self.transcript_top + int(ratio * travel)
            thumb_rect = pygame.Rect(track_x, thumb_y, track_w, thumb_h)
            pygame.draw.rect(surface, ACCENT, thumb_rect, border_radius=track_w // 2)
        surface.set_clip(previous_clip)

    def _draw_input(self, surface) -> None:
        radius = max(6, int(10 * self.scale))
        pygame.draw.rect(surface, INPUT_BG, self.input_rect, border_radius=radius)
        pygame.draw.rect(
            surface,
            GOLD if self.mode == "shell" else ACCENT,
            self.input_rect,
            max(1, int(2 * self.scale)),
            border_radius=radius,
        )
        font = self.mono
        if font is not None:
            inner = self.input_rect.inflate(-self.pad_x * 2, -self.pad_y * 2)
            prefix = "$ " if self.mode == "shell" else "› "
            prefix_color = GOLD if self.mode == "shell" else ACCENT
            prefix_surf = font.render(prefix, True, prefix_color)
            text_y = self.input_rect.centery - font.get_height() // 2
            surface.blit(prefix_surf, (inner.x, text_y))
            text_x = inner.x + prefix_surf.get_width()
            available = max(10, inner.right - text_x - 4)
            if self.input_text:
                shown = self.input_text
                while shown and font.size(shown)[0] > available:
                    shown = shown[1:]
                color = TEXT
            else:
                shown = (
                    "Run a shell command in this workspace..."
                    if self.mode == "shell"
                    else "Ask DeepSeek about this workspace..."
                )
                color = DIM
            previous_clip = surface.get_clip()
            surface.set_clip(self.input_rect.inflate(-2, -2))
            rendered = font.render(shown, True, color)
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

    def _draw_footer(self, surface) -> None:
        if self.mono_small is None:
            return
        usage = self.session.get("usage", {}) if self.session else {}
        total = self.session.get("cost", 0.0) if self.session else 0.0
        footer = (
            f"IN {format_tokens(usage.get('input', 0))}  "
            f"OUT {format_tokens(usage.get('output', 0))}  "
            f"CACHE {format_tokens(usage.get('cache_read', 0))}  "
            f"TOTAL {format_tokens(usage.get('total', 0))}  "
            f"COST ${float(total):.4f}"
        )
        rendered = self.mono_small.render(footer, True, DIM)
        surface.blit(rendered, (self.margin_x, self.status_y))

        now = datetime.now(timezone.utc)
        off_peak = not is_deepseek_peak(now, self.holidays)
        phase = "OFF-PEAK 50% OFF" if off_peak else "PEAK"
        phase_color = ACCENT if off_peak else PEAK_COLOR
        if self._notice and time.monotonic() < self._notice_until:
            phase_text = self._notice
            phase_color = GOLD
        else:
            phase_text = phase
        phase_surf = self.mono_small.render(phase_text, True, phase_color)
        phase_x = self.width - self.margin_x - phase_surf.get_width()
        surface.blit(phase_surf, (phase_x, self.status_y))

        # Dot + UTC clock sit in the footer beside the phase label so they do
        # not overlap the header buttons (the global overlay is skipped here).
        gap = max(8, int(10 * self.scale))
        left_footer_right = self.margin_x + rendered.get_width() + gap
        inline_radius = max(
            2, min(self.dot_radius, max(2, self.status_h // 2 - 1)))
        draw_indicator_line(
            surface,
            phase_x - gap,
            self.status_y + self.status_h // 2,
            self.mono_small,
            show_dot=self.show_dot,
            clock_mode=self.clock_mode,
            dot_radius=inline_radius,
            holidays=self.holidays,
            now=now,
            min_x=left_footer_right,
            gap=gap,
            badge=False,
            off_peak_color=ACCENT,
            peak_color=PEAK_COLOR,
            halo_color=BG_TOP,
        )

    def _draw_sessions_overlay(self, surface) -> None:
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill(OVERLAY_DIM)
        surface.blit(dim, (0, 0))
        margin_y = max(16, int(self.height * 0.055))
        panel = pygame.Rect(
            self.margin_x,
            margin_y,
            self.width - self.margin_x * 2,
            self.height - margin_y * 2,
        )
        self._session_overlay_panel = panel
        radius = max(8, int(14 * self.scale))
        pygame.draw.rect(surface, PANEL_BG, panel, border_radius=radius)
        pygame.draw.rect(
            surface, LINE, panel, max(1, int(2 * self.scale)), border_radius=radius
        )
        title_font = self.title_font
        title_h = 24
        if title_font is not None:
            rendered = title_font.render("WORKSPACE SESSIONS", True, ACCENT)
            title_h = rendered.get_height()
            surface.blit(
                rendered,
                (panel.x + self.pad_x * 2, panel.y + max(10, int(12 * self.scale))),
            )
        footer_h = 14
        if self.mono_small is not None:
            footer = "Click: open session   ↑/↓ or wheel: scroll   Esc: close"
            rendered = self.mono_small.render(footer, True, DIM)
            footer_h = rendered.get_height() + max(10, int(12 * self.scale))
            surface.blit(
                rendered,
                (
                    panel.x + self.pad_x * 2,
                    panel.bottom - footer_h + max(2, int(4 * self.scale)),
                ),
            )
        list_top = panel.y + max(10, int(12 * self.scale)) + title_h + max(
            14, int(20 * self.scale)
        )
        list_bottom = panel.bottom - max(footer_h, 20) - max(4, int(6 * self.scale))
        row_h = max(46, int(self.unit * 0.110))
        visible = max(1, (list_bottom - list_top) // row_h)
        self._session_visible_rows = visible
        sessions = sorted(
            self.entry.get("sessions", []) if self.entry else [],
            key=lambda s: s.get("updated", 0),
            reverse=True,
        )
        max_scroll = max(0, len(sessions) - visible)
        self._session_list_scroll = max(
            0, min(max_scroll, self._session_list_scroll)
        )
        self._session_rows = []
        if not sessions:
            if self.mono is not None:
                rendered = self.mono.render("No saved sessions yet.", True, DIM)
                surface.blit(
                    rendered,
                    rendered.get_rect(
                        center=(panel.centerx, (list_top + list_bottom) // 2)
                    ),
                )
            return
        row_radius = max(5, int(8 * self.scale))
        active_id = self.session.get("id") if self.session else None
        for i in range(visible):
            index = self._session_list_scroll + i
            if index >= len(sessions):
                break
            session = sessions[index]
            row_rect = pygame.Rect(
                panel.x + self.pad_x,
                list_top + i * row_h,
                panel.width - self.pad_x * 2,
                row_h - max(4, int(5 * self.scale)),
            )
            active = session.get("id") == active_id
            pygame.draw.rect(
                surface,
                ROW_SELECTED if active else ROW_BG,
                row_rect,
                border_radius=row_radius,
            )
            if active:
                pygame.draw.rect(
                    surface,
                    ACCENT,
                    row_rect,
                    max(1, int(1 * self.scale)),
                    border_radius=row_radius,
                )
            title = workspace_store.session_title(session)
            if self.mono is not None:
                max_w = row_rect.width - self.pad_x * 2 - (66 if active else 0)
                while len(title) > 4 and self.mono.size(title)[0] > max_w:
                    title = title[:-4].rstrip() + "..."
                rendered = self.mono.render(title, True, TEXT)
                surface.blit(
                    rendered,
                    (
                        row_rect.x + self.pad_x,
                        row_rect.y + max(4, int(5 * self.scale)),
                    ),
                )
            if active and self.mono_small is not None:
                tag = self.mono_small.render("ACTIVE", True, ACCENT)
                surface.blit(
                    tag,
                    (
                        row_rect.right - self.pad_x - tag.get_width(),
                        row_rect.y + max(5, int(7 * self.scale)),
                    ),
                )
            if self.mono_small is not None:
                updated = datetime.fromtimestamp(
                    session.get("updated", time.time())
                ).strftime("%Y-%m-%d %H:%M")
                count = len(session.get("messages", []))
                meta = (
                    f"{updated} · {count} message"
                    + ("" if count == 1 else "s")
                )
                rendered = self.mono_small.render(meta, True, DIM)
                surface.blit(
                    rendered,
                    (
                        row_rect.x + self.pad_x,
                        row_rect.bottom
                        - rendered.get_height()
                        - max(3, int(4 * self.scale)),
                    ),
                )
            self._session_rows.append((row_rect, session.get("id", "")))

    def _draw_picker(self, surface) -> None:
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill(OVERLAY_DIM)
        surface.blit(dim, (0, 0))
        margin_y = max(16, int(self.height * 0.06))
        panel = pygame.Rect(
            self.margin_x,
            margin_y,
            self.width - self.margin_x * 2,
            self.height - margin_y * 2,
        )
        self._picker_panel = panel
        radius = max(8, int(14 * self.scale))
        pygame.draw.rect(surface, PANEL_BG, panel, border_radius=radius)
        pygame.draw.rect(
            surface, LINE, panel, max(1, int(2 * self.scale)), border_radius=radius
        )

        title = self.title_font.render("WORKSPACE BROWSER", True, ACCENT) if self.title_font else None
        y = panel.y + max(10, int(12 * self.scale))
        if title is not None:
            surface.blit(title, (panel.x + self.pad_x * 2, y))
            y += title.get_height() + max(8, int(10 * self.scale))

        # Typable path field.
        path_rect = pygame.Rect(
            panel.x + self.pad_x * 2,
            y,
            panel.width - self.pad_x * 4,
            max(28, int(self.unit * 0.060)),
        )
        new_folder_mode = self.picker_mode == "new_folder"
        field_accent = GOLD if new_folder_mode else ACCENT
        pygame.draw.rect(surface, INPUT_BG, path_rect, border_radius=6)
        pygame.draw.rect(
            surface, field_accent, path_rect, max(1, int(2 * self.scale)), border_radius=6
        )
        if self.picker_font is not None:
            prefix = "New folder: " if new_folder_mode else "Path: "
            prefix_surf = self.picker_font.render(prefix, True, field_accent)
            text_y = path_rect.centery - self.picker_font.get_height() // 2
            surface.blit(prefix_surf, (path_rect.x + self.pad_x, text_y))
            text_x = path_rect.x + self.pad_x + prefix_surf.get_width()
            available = path_rect.right - self.pad_x - text_x - 4
            field_value = (
                self.picker_new_name if new_folder_mode else self.picker_path_text
            )
            if field_value:
                shown = field_value
                while shown and self.picker_font.size(shown)[0] > available:
                    shown = shown[1:]
                color = TEXT
            else:
                shown = (
                    "type folder name, Enter to create..."
                    if new_folder_mode
                    else "type a folder path, or pick from the list below..."
                )
                color = DIM
            surface.blit(self.picker_font.render(shown, True, color), (text_x, text_y))
            if int(self.time * 2) % 2 == 0:
                cursor_x = text_x + self.picker_font.size(shown)[0] + 2
                pygame.draw.rect(
                    surface,
                    ACCENT,
                    pygame.Rect(
                        cursor_x,
                        text_y + 2,
                        max(2, int(2 * self.scale)),
                        max(4, self.picker_font.get_height() - 4),
                    ),
                )
        if self.picker_message and self.mono_small is not None:
            msg_color = GOLD if self.picker_message.startswith("Created") else ERROR_TEXT
            msg_surf = self.mono_small.render(self.picker_message, True, msg_color)
            surface.blit(
                msg_surf,
                (
                    panel.x + self.pad_x * 2,
                    path_rect.bottom + max(4, int(5 * self.scale)),
                ),
            )
        y = path_rect.bottom + max(8, int(10 * self.scale))
        if self.picker_message:
            y += self.mono_small.get_height() + max(2, int(3 * self.scale)) if self.mono_small else 0

        footer_h = 18
        if self.mono_small is not None:
            if new_folder_mode:
                footer_text = (
                    "Type folder name + Enter: create · Esc: cancel new folder"
                )
            else:
                footer_text = (
                    "Type path + Enter · ↑/↓ select · Enter open/use/insert · Ctrl+N new folder · Esc close"
                )
            footer_surf = self.mono_small.render(footer_text, True, DIM)
            footer_h = footer_surf.get_height() + max(4, int(6 * self.scale))
            surface.blit(
                footer_surf,
                (
                    panel.x + self.pad_x * 2,
                    panel.bottom - footer_h,
                ),
            )
        list_top = y
        list_bottom = panel.bottom - footer_h - max(4, int(5 * self.scale))
        row_h = max(26, int(self.unit * 0.070))
        visible = max(1, (list_bottom - list_top) // row_h)
        self._picker_visible = visible
        entries = self._picker_entries
        if entries:
            self.picker_selected = max(0, min(len(entries) - 1, self.picker_selected))
        max_scroll = max(0, len(entries) - visible)
        self.picker_scroll = max(0, min(max_scroll, self.picker_scroll))
        self._picker_rows = []
        row_font = self.picker_font or self.mono
        for i in range(visible):
            index = self.picker_scroll + i
            if index >= len(entries):
                break
            entry = entries[index]
            row_rect = pygame.Rect(
                panel.x + self.pad_x,
                list_top + i * row_h,
                panel.width - self.pad_x * 2,
                row_h - max(3, int(4 * self.scale)),
            )
            selected = index == self.picker_selected
            pygame.draw.rect(
                surface,
                ROW_SELECTED if selected else ROW_BG,
                row_rect,
                border_radius=max(4, int(6 * self.scale)),
            )
            if selected:
                pygame.draw.rect(
                    surface,
                    ACCENT,
                    row_rect,
                    max(1, int(1 * self.scale)),
                    border_radius=max(4, int(6 * self.scale)),
                )
            if row_font is not None:
                label = entry.get("label", "")
                label = self._truncate(label, row_font, row_rect.width - self.pad_x * 2)
                kind = entry.get("kind")
                color = TEXT
                if kind in ("recent", "new_folder"):
                    color = GOLD
                elif kind == "use":
                    color = ACCENT
                elif kind == "file":
                    color = OUTPUT_TEXT
                rendered = row_font.render(label, True, color)
                surface.blit(
                    rendered,
                    (
                        row_rect.x + self.pad_x,
                        row_rect.centery - rendered.get_height() // 2,
                    ),
                )
            self._picker_rows.append((row_rect, index))
        if not entries and self.mono is not None:
            rendered = self.mono.render("No files or folders found.", True, DIM)
            surface.blit(
                rendered,
                rendered.get_rect(
                    center=(panel.centerx, (list_top + list_bottom) // 2)
                ),
            )

    def _wrap_cols(self, text: str, cols: int) -> list[str]:
        lines: list[str] = []
        for raw in text.expandtabs(4).splitlines() or [""]:
            if not raw:
                lines.append("")
                continue
            while len(raw) > cols:
                lines.append(raw[:cols])
                raw = raw[cols:]
            lines.append(raw)
        return lines or [""]

    def _draw_confirm(self, surface) -> None:
        confirm = self._confirm
        if confirm is None:
            return
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill(OVERLAY_DIM)
        surface.blit(dim, (0, 0))

        margin_x = max(16, int(self.width * 0.06))
        margin_y = max(14, int(self.height * 0.06))
        max_h = self.height - margin_y * 2
        panel_w = min(self.width - margin_x * 2, 700)
        pad = self.pad_x * 2
        title_font = self.title_font or self.header_font
        title_text = f"CONFIRM TOOL: {str(confirm.get('name', '')).upper()}"
        title_h = title_font.get_height() if title_font else 20
        sub_h = self.mono_small.get_height() if self.mono_small else 12
        buttons_h = max(28, int(self.unit * 0.062))
        body_cols = max(20, (panel_w - pad * 2) // self.char_w)
        body_lines: list[str] = []
        for line in confirm.get("preview", []):
            body_lines.extend(self._wrap_cols(str(line), body_cols))
        fixed = pad * 2 + title_h + 6 + sub_h + 10 + buttons_h + 12
        max_body_lines = max(1, (max_h - fixed) // self.line_h)
        if len(body_lines) > max_body_lines:
            body_lines = body_lines[: max(1, max_body_lines - 1)] + [
                "… (preview truncated)"
            ]
        content_h = fixed + len(body_lines) * self.line_h
        panel_h = min(max_h, max(content_h, fixed + self.line_h))
        panel = pygame.Rect(
            (self.width - panel_w) // 2,
            (self.height - panel_h) // 2,
            panel_w,
            panel_h,
        )
        radius = max(8, int(14 * self.scale))
        pygame.draw.rect(surface, PANEL_BG, panel, border_radius=radius)
        pygame.draw.rect(
            surface, GOLD, panel, max(1, int(2 * self.scale)), border_radius=radius
        )

        x = panel.x + pad
        y = panel.y + pad
        if title_font is not None:
            rendered = title_font.render(title_text, True, GOLD)
            surface.blit(rendered, (x, y))
        y += title_h + 6
        if self.mono_small is not None:
            session_prompt = bool(confirm.get("session_prompt"))
            subtitle = (
                "Approve this and any later code changes in this session?"
                if session_prompt
                else "This action requires your approval before it runs."
            )
            rendered = self.mono_small.render(subtitle, True, DIM)
            surface.blit(rendered, (x, y))
        y += sub_h + 10
        if self.mono is not None:
            for line in body_lines:
                color = TEXT
                stripped = line.strip()
                if stripped.startswith("-"):
                    color = DIFF_DEL_FG
                elif stripped.startswith("+"):
                    color = DIFF_ADD_FG
                elif stripped.startswith("@@"):
                    color = DIM
                rendered = self.mono.render(line, True, color)
                surface.blit(rendered, (x, y))
                y += self.line_h

        button_font = self.button_font
        button_pad = max(10, int(14 * self.scale))
        session_prompt = bool(confirm.get("session_prompt"))
        allow_label = "ALLOW SESSION (Enter)" if session_prompt else "ALLOW (Enter)"
        deny_label = "DENY (Esc)"
        allow_w = max(
            90,
            (button_font.size(allow_label)[0] if button_font else 90)
            + button_pad * 2,
        )
        deny_w = max(
            82,
            (button_font.size(deny_label)[0] if button_font else 82)
            + button_pad * 2,
        )
        bar_y = panel.bottom - pad - buttons_h
        allow_rect = pygame.Rect(
            panel.right - pad - allow_w, bar_y, allow_w, buttons_h
        )
        deny_rect = pygame.Rect(
            allow_rect.x - max(8, int(10 * self.scale)) - deny_w,
            bar_y,
            deny_w,
            buttons_h,
        )
        self._confirm_allow_rect = allow_rect
        self._confirm_deny_rect = deny_rect
        btn_radius = max(5, int(8 * self.scale))
        pygame.draw.rect(surface, ACCENT, allow_rect, border_radius=btn_radius)
        pygame.draw.rect(
            surface, DENY_BG, deny_rect, border_radius=btn_radius
        )
        pygame.draw.rect(
            surface,
            ERROR_TEXT,
            deny_rect,
            max(1, int(1 * self.scale)),
            border_radius=btn_radius,
        )
        if button_font is not None:
            allow_text = button_font.render(allow_label, True, ACCENT_FG)
            surface.blit(allow_text, allow_text.get_rect(center=allow_rect.center))
            deny_text = button_font.render(deny_label, True, ERROR_TEXT)
            surface.blit(deny_text, deny_text.get_rect(center=deny_rect.center))

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))
        self._draw_header(surface)
        self._draw_transcript(surface)
        self._draw_input(surface)
        self._draw_footer(surface)
        if self.picker_open:
            self._draw_picker(surface)
        if self._confirm is not None:
            self._draw_confirm(surface)
        if self.session_overlay_open:
            self._draw_sessions_overlay(surface)
        if self._idle_settings.open:
            self._idle_settings.draw(surface)
