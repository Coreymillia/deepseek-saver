#!/usr/bin/env python3
"""On-screen Chatbot Screensaver settings overlay.

Shared by DeepSeek Chat, DeepSeek Adventure, and DeepSeek Workspace.
"""

from __future__ import annotations

import time

import pygame

import config as appconfig
import ui_theme


class ChatbotIdleSettings:
    """Overlay for choosing the chatbot idle effect and timeout."""

    def __init__(self, owner) -> None:
        self.owner = owner
        self.open = False
        self.selected = 0
        self.scroll = 0
        self.visible = 5
        self.rows: list[tuple[pygame.Rect, int]] = []
        self.panel = pygame.Rect(0, 0, 0, 0)
        self.minus_rect = pygame.Rect(0, 0, 0, 0)
        self.plus_rect = pygame.Rect(0, 0, 0, 0)
        self._fonts: dict[tuple[int, bool, bool], object] = {}
        self._active_saver = ""
        self._timeout = 120

    # --- data helpers ---
    @staticmethod
    def _options() -> list[tuple[str, str]]:
        options = [("", "Off — no idle effect")]
        for name in appconfig.chatbot_saver_options():
            info = appconfig.SAVERS.get(name, {})
            options.append((name, info.get("name", name)))
        return options

    def _font(self, size: int, bold: bool = False, mono: bool = False):
        key = (size, bold, mono)
        font = self._fonts.get(key)
        if font is None:
            families = (
                "dejavusansmono,liberationmono,monospace"
                if mono
                else "dejavusans,arial,helvetica"
            )
            try:
                font = pygame.font.SysFont(families, size, bold=bold)
            except Exception:
                font = False
            self._fonts[key] = font
        return font or None

    def _ensure_visible(self) -> None:
        visible = max(1, self.visible)
        if self.selected < self.scroll:
            self.scroll = self.selected
        elif self.selected >= self.scroll + visible:
            self.scroll = self.selected - visible + 1

    def open_overlay(self) -> None:
        cfg = appconfig.load_config()
        self._active_saver = cfg.get("deepseek_chatbot_saver", "") or ""
        self._timeout = int(cfg.get("deepseek_chatbot_timeout", 120) or 120)
        options = self._options()
        self.selected = 0
        for index, (name, _label) in enumerate(options):
            if name == self._active_saver:
                self.selected = index
                break
        self.scroll = 0
        self._ensure_visible()
        self.rows = []
        self.open = True

    def close(self) -> None:
        self.open = False
        self.rows = []

    def _select_current(self) -> None:
        options = self._options()
        if not (0 <= self.selected < len(options)):
            return
        value = options[self.selected][0]
        self._active_saver = value
        cfg = appconfig.load_config()
        cfg["deepseek_chatbot_saver"] = value
        appconfig.save_config(cfg)

    def _adjust_timeout(self, delta: int) -> None:
        seconds = max(30, min(7200, int(self._timeout) + int(delta)))
        if seconds == self._timeout:
            return
        self._timeout = seconds
        cfg = appconfig.load_config()
        cfg["deepseek_chatbot_timeout"] = seconds
        appconfig.save_config(cfg)

    # --- events ---
    def handle_event(self, event) -> bool:
        if not self.open:
            return False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.close()
                return False
            if event.key == pygame.K_UP or event.key == pygame.K_k:
                total = len(self._options())
                self.selected = (self.selected - 1) % total
                self._ensure_visible()
                return False
            if event.key == pygame.K_DOWN or event.key == pygame.K_j:
                total = len(self._options())
                self.selected = (self.selected + 1) % total
                self._ensure_visible()
                return False
            if event.key == pygame.K_PAGEUP:
                self.selected = max(0, self.selected - self.visible)
                self._ensure_visible()
                return False
            if event.key == pygame.K_PAGEDOWN:
                self.selected = min(
                    len(self._options()) - 1, self.selected + self.visible
                )
                self._ensure_visible()
                return False
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._select_current()
                return False
            if (
                event.key in (pygame.K_LEFT, pygame.K_MINUS, pygame.K_KP_MINUS)
                or getattr(event, "unicode", "") == "-"
            ):
                self._adjust_timeout(-60)
                return False
            if (
                event.key in (pygame.K_RIGHT, pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS)
                or getattr(event, "unicode", "") == "+"
            ):
                self._adjust_timeout(60)
                return False
            return False

        if event.type == getattr(pygame, "MOUSEWHEEL", -1):
            if getattr(event, "y", 0):
                total = len(self._options())
                self.selected = max(
                    0, min(total - 1, self.selected - int(event.y))
                )
                self._ensure_visible()
            return False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.minus_rect.collidepoint(event.pos):
                self._adjust_timeout(-60)
                return False
            if self.plus_rect.collidepoint(event.pos):
                self._adjust_timeout(60)
                return False
            for rect, index in self.rows:
                if rect.collidepoint(event.pos):
                    self.selected = index
                    self._select_current()
                    return False
            if not self.panel.collidepoint(event.pos):
                self.close()
            return False
        return False

    # --- drawing ---
    def _button(
        self,
        surface,
        rect: pygame.Rect,
        label: str,
        font,
        colors: dict,
    ) -> None:
        radius = max(4, int(7 * self.owner.scale))
        pygame.draw.rect(surface, colors["button_bg"], rect, border_radius=radius)
        pygame.draw.rect(
            surface,
            colors["line"],
            rect,
            max(1, int(1 * self.owner.scale)),
            border_radius=radius,
        )
        if font is not None:
            rendered = font.render(label, True, colors["text"])
            surface.blit(rendered, rendered.get_rect(center=rect.center))

    def draw(self, surface) -> None:
        if not self.open:
            return
        owner = self.owner
        width = owner.width
        height = owner.height
        unit = min(width, height)
        scale = max(0.5, unit / 480.0)
        theme = ui_theme.get_theme(getattr(owner, "theme_id", "default"))
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill(theme["overlay_dim"])
        surface.blit(overlay, (0, 0))

        margin_x = max(16, int(width * 0.06))
        margin_y = max(14, int(height * 0.055))
        panel = pygame.Rect(
            margin_x,
            margin_y,
            width - margin_x * 2,
            height - margin_y * 2,
        )
        self.panel = panel
        radius = max(8, int(14 * scale))
        pygame.draw.rect(surface, theme["panel_bg"], panel, border_radius=radius)
        pygame.draw.rect(
            surface,
            theme["line"],
            panel,
            max(1, int(2 * scale)),
            border_radius=radius,
        )

        pad = max(10, int(14 * scale))
        title_font = self._font(max(15, int(unit * 0.052)), bold=True)
        sub_font = self._font(max(9, int(unit * 0.022)), mono=True)
        row_font = self._font(max(11, int(unit * 0.030)), mono=True)
        btn_font = self._font(max(12, int(unit * 0.032)), bold=True, mono=True)

        y = panel.y + pad
        if title_font is not None:
            rendered = title_font.render("CHATBOT SCREENSAVER", True, theme["accent"])
            surface.blit(rendered, (panel.x + pad, y))
            y += rendered.get_height() + max(4, int(5 * scale))
        if sub_font is not None:
            subtitle = (
                "Idle effect for DeepSeek Chat, Adventure, and Workspace (not Greeter)."
            )
            rendered = sub_font.render(subtitle, True, theme["dim"])
            surface.blit(rendered, (panel.x + pad, y))
            y += rendered.get_height() + max(10, int(12 * scale))

        # Timeout row with -/+ buttons.
        timeout_h = max(30, int(unit * 0.068))
        timeout_rect = pygame.Rect(
            panel.x + pad, y, panel.width - pad * 2, timeout_h
        )
        pygame.draw.rect(
            surface,
            theme["row_bg"],
            timeout_rect,
            border_radius=max(4, int(6 * scale)),
        )
        if row_font is not None:
            timeout_text = (
                f"Screensaver timeout: {appconfig.format_timeout(self._timeout)}"
            )
            rendered = row_font.render(timeout_text, True, theme["text"])
            surface.blit(
                rendered,
                (
                    timeout_rect.x + pad,
                    timeout_rect.centery - rendered.get_height() // 2,
                ),
            )
        btn_w = max(28, int(unit * 0.062))
        btn_gap = max(5, int(7 * scale))
        plus_rect = pygame.Rect(
            timeout_rect.right - pad - btn_w,
            timeout_rect.y + (timeout_h - btn_w) // 2,
            btn_w,
            btn_w,
        )
        minus_rect = pygame.Rect(
            plus_rect.x - btn_gap - btn_w,
            plus_rect.y,
            btn_w,
            btn_w,
        )
        self.minus_rect = minus_rect
        self.plus_rect = plus_rect
        self._button(surface, minus_rect, "-", btn_font, theme)
        self._button(surface, plus_rect, "+", btn_font, theme)
        y += timeout_h + max(10, int(12 * scale))

        footer_h = max(16, int(unit * 0.040))
        list_bottom = panel.bottom - pad - footer_h - max(4, int(5 * scale))
        row_h = max(30, int(unit * 0.072))
        visible = max(1, (list_bottom - y) // row_h)
        self.visible = visible
        options = self._options()
        max_scroll = max(0, len(options) - visible)
        self.scroll = max(0, min(max_scroll, self.scroll))
        self.selected = max(0, min(len(options) - 1, self.selected))
        self._ensure_visible()
        self.rows = []

        row_radius = max(4, int(6 * scale))
        for i in range(visible):
            index = self.scroll + i
            if index >= len(options):
                break
            name, label = options[index]
            row_rect = pygame.Rect(
                panel.x + pad,
                y + i * row_h,
                panel.width - pad * 2,
                row_h - max(3, int(4 * scale)),
            )
            selected = index == self.selected
            active = name == self._active_saver
            pygame.draw.rect(
                surface,
                theme["row_selected"] if selected else theme["row_bg"],
                row_rect,
                border_radius=row_radius,
            )
            if selected or active:
                pygame.draw.rect(
                    surface,
                    theme["accent"] if selected else theme["line"],
                    row_rect,
                    max(1, int(1 * scale)),
                    border_radius=row_radius,
                )
            if row_font is not None:
                max_w = row_rect.width - pad * 2 - (66 if active else 0)
                shown = label
                while len(shown) > 4 and row_font.size(shown)[0] > max_w:
                    shown = shown[:-4].rstrip() + "..."
                rendered = row_font.render(shown, True, theme["text"])
                surface.blit(
                    rendered,
                    (
                        row_rect.x + pad,
                        row_rect.centery - rendered.get_height() // 2,
                    ),
                )
            if active and sub_font is not None:
                tag = sub_font.render("ACTIVE", True, theme["accent"])
                surface.blit(
                    tag,
                    (
                        row_rect.right - pad - tag.get_width(),
                        row_rect.centery - tag.get_height() // 2,
                    ),
                )
            self.rows.append((row_rect, index))

        if sub_font is not None:
            footer = (
                "Click/Enter: choose   -/+ or ←/→: timeout   "
                "↑/↓ or wheel: scroll   Esc: close"
            )
            rendered = sub_font.render(footer, True, theme["dim"])
            surface.blit(
                rendered,
                (
                    panel.x + pad,
                    panel.bottom - pad - rendered.get_height(),
                ),
            )
