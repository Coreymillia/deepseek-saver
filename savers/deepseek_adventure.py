#!/usr/bin/env python3
"""Text-based choose-your-own-adventure mode built on DeepSeek Chat UI."""

from __future__ import annotations

import pygame

import config as appconfig
import ui_theme
from meta_images import meta_model_name
from adventure_presets import (
    ADVENTURE_PRESET_IDS,
    DEFAULT_ADVENTURE_PRESET,
    TEXT_ADVENTURE_PRESETS,
    get_adventure_preset,
    normalize_adventure_preset,
)
from savers.deepseek_chat_saver import DeepSeekChat, DIM, TEXT, LINE, ACCENT, GOLD

ROW_BG = (20, 27, 50)
ROW_SELECTED = (20, 42, 68)


class DeepSeekAdventure(DeepSeekChat):
    """DeepSeek chat with choose-your-own-adventure presets."""

    interactive = True
    show_cursor = True
    SESSIONS_PATH = appconfig.DEEPSEEK_ADVENTURE_SESSIONS_PATH
    GROQ_SESSIONS_PATH = appconfig.GROQ_ADVENTURE_SESSIONS_PATH

    def __init__(self, width: int, height: int, preset: str | None = None) -> None:
        cfg = appconfig.load_config()
        self._requested_preset = normalize_adventure_preset(
            preset if preset is not None else cfg.get("deepseek_adventure_preset", DEFAULT_ADVENTURE_PRESET)
        )
        self._preset_overlay_open = False
        self._preset_selected = 0
        self._preset_scroll = 0
        self._preset_rows: list[tuple[pygame.Rect, int]] = []
        self._preset_visible = 5
        self._preset_panel = pygame.Rect(0, 0, 0, 0)
        self._illustrated_confirm_open = False
        self._illustrated_confirm_panel = pygame.Rect(0, 0, 0, 0)
        self._illustrated_confirm_cancel = pygame.Rect(0, 0, 0, 0)
        self._illustrated_confirm_continue = pygame.Rect(0, 0, 0, 0)
        super().__init__(width, height)
        self._layout_preset_button()
        self._update_input_placeholder()

    # --- identity / initial turn overrides ---
    def _preset_identity(self, preset_id: str) -> dict:
        preset = get_adventure_preset(preset_id)
        return {
            "id": preset["id"],
            "name": preset["name"],
            "prompt": preset["system_prompt"],
            "setup_message": preset.get("setup_message", ""),
            "starter_prompt": preset.get("starter_prompt", ""),
            "image_per_turn": bool(preset.get("image_per_turn", False)),
        }

    def _load_identity(self, cfg: dict) -> dict:
        return self._preset_identity(self._requested_preset)

    def _sync_identity_from_session(self, session: dict) -> None:
        if not isinstance(session, dict):
            return
        raw_preset = session.get("persona")
        preset_id = (
            raw_preset if raw_preset in ADVENTURE_PRESET_IDS else DEFAULT_ADVENTURE_PRESET
        )
        self._requested_preset = preset_id
        self.persona = self._preset_identity(preset_id)
        self._update_input_placeholder()

    def _update_input_placeholder(self) -> None:
        if self._requested_preset == "word-duel":
            self.input_placeholder = "Type your word..."
        elif self._is_illustrated_mode():
            self.input_placeholder = "Type a number or describe your action..."
        else:
            self.input_placeholder = "Type a number or your own action..."

    def _start_initial_turn(self) -> None:
        preset = get_adventure_preset(self._requested_preset)
        setup_message = preset.get("setup_message", "")
        if not setup_message:
            setup_message = (
                f"{preset['name']} — quick setup:\n"
                "1. Genre / world? (science fiction, fantasy, detective, horror, or anything else)\n"
                "2. Setting or starting situation? (optional)\n"
                "3. Difficulty / tone? (relaxed / normal / brutal)"
                "\nType your answers in one message and the adventure begins."
            )
        self._add_message("assistant", setup_message)

    # --- Illustrated Adventure paid-image confirmation ---
    def _before_submit(self) -> bool:
        if not self._is_illustrated_mode():
            return True
        if not self.meta_api_key:
            self._add_message(
                "error",
                "Meta API key is not configured. Run 'system-screensaver settings' "
                "→ Meta to add it before starting Illustrated Adventure.",
            )
            return False
        if not self._illustrated_confirmed:
            self._open_illustrated_confirm()
            return False
        return True

    def _open_illustrated_confirm(self) -> None:
        self.overlay_open = False
        self._preset_overlay_open = False
        self._illustrated_confirm_open = True

    def _close_illustrated_confirm(self) -> None:
        self._illustrated_confirm_open = False

    def _confirm_illustrated(self) -> None:
        self._illustrated_confirm_open = False
        self._illustrated_confirmed = True
        self._submit()

    def _new_session(self) -> None:
        self._illustrated_confirm_open = False
        super()._new_session()

    def _handle_illustrated_confirm_event(self, event) -> bool:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE or event.key == pygame.K_n:
                self._close_illustrated_confirm()
                return False
            if event.key in (
                pygame.K_RETURN,
                pygame.K_KP_ENTER,
                pygame.K_y,
            ):
                self._confirm_illustrated()
                return False
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._illustrated_confirm_cancel.collidepoint(event.pos):
                self._close_illustrated_confirm()
                return False
            if self._illustrated_confirm_continue.collidepoint(event.pos):
                self._confirm_illustrated()
                return False
            if not self._illustrated_confirm_panel.collidepoint(event.pos):
                self._close_illustrated_confirm()
            return False
        return False

    # --- header PRESETS button ---
    def _layout_preset_button(self) -> None:
        pad = max(6, int(9 * self.scale))
        gap = max(6, int(8 * self.scale))
        label = "PRESETS"
        width = max(
            60,
            (self.button_font.size(label)[0] if self.button_font else 54) + pad * 2,
        )
        anchor_rect = getattr(self, "idle_rect", getattr(self, "theme_rect", self.sessions_rect))
        self.preset_rect = pygame.Rect(
            anchor_rect.x - gap - width,
            anchor_rect.y,
            width,
            anchor_rect.height,
        )

    def _relayout_extra_buttons(self) -> None:
        self._layout_preset_button()

    def _leftmost_header_button_x(self) -> int:
        if hasattr(self, "preset_rect"):
            return min(self.preset_rect.x, self.idle_rect.x, self.theme_rect.x)
        return self.idle_rect.x

    def _draw_header(self, surface) -> None:
        super()._draw_header(surface)
        self._draw_header_button(surface, self.preset_rect, "PRESETS")

    # --- preset overlay ---
    def _open_preset_overlay(self) -> None:
        self.overlay_open = False
        self._preset_overlay_open = True
        self._preset_selected = 0
        self._preset_scroll = 0
        self._preset_rows = []
        for idx, preset in enumerate(TEXT_ADVENTURE_PRESETS):
            if preset["id"] == self._requested_preset:
                self._preset_selected = idx
                break

    def _close_preset_overlay(self) -> None:
        self._preset_overlay_open = False
        self._preset_rows = []

    def _ensure_preset_visible(self) -> None:
        visible = max(1, self._preset_visible)
        if self._preset_selected < self._preset_scroll:
            self._preset_scroll = self._preset_selected
        elif self._preset_selected >= self._preset_scroll + visible:
            self._preset_scroll = self._preset_selected - visible + 1

    def _select_preset(self, preset_id: str) -> None:
        preset_id = normalize_adventure_preset(preset_id)
        self._requested_preset = preset_id
        self.persona = self._preset_identity(preset_id)
        self._update_input_placeholder()
        cfg = appconfig.load_config()
        cfg["deepseek_adventure_preset"] = preset_id
        appconfig.save_config(cfg)
        self._close_preset_overlay()
        self._new_session()

    def _handle_preset_overlay_event(self, event) -> bool:
        total = len(TEXT_ADVENTURE_PRESETS)
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self._close_preset_overlay()
                return False
            if event.key == pygame.K_UP:
                self._preset_selected = (self._preset_selected - 1) % total
                self._ensure_preset_visible()
                return False
            if event.key == pygame.K_DOWN:
                self._preset_selected = (self._preset_selected + 1) % total
                self._ensure_preset_visible()
                return False
            if event.key == pygame.K_PAGEUP:
                self._preset_selected = max(0, self._preset_selected - self._preset_visible)
                self._ensure_preset_visible()
                return False
            if event.key == pygame.K_PAGEDOWN:
                self._preset_selected = min(
                    total - 1, self._preset_selected + self._preset_visible
                )
                self._ensure_preset_visible()
                return False
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if 0 <= self._preset_selected < total:
                    self._select_preset(TEXT_ADVENTURE_PRESETS[self._preset_selected]["id"])
                return False
            return False

        if event.type == getattr(pygame, "MOUSEWHEEL", -1):
            if getattr(event, "y", 0):
                delta = -int(event.y)
                self._preset_selected = max(
                    0, min(total - 1, self._preset_selected + delta)
                )
                self._ensure_preset_visible()
            return False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, index in self._preset_rows:
                if rect.collidepoint(event.pos):
                    if 0 <= index < total:
                        self._preset_selected = index
                        self._select_preset(TEXT_ADVENTURE_PRESETS[index]["id"])
                    return False
            if not self._preset_panel.collidepoint(event.pos):
                self._close_preset_overlay()
            return False
        return False

    def handle_event(self, event) -> bool:
        if self._illustrated_confirm_open:
            return self._handle_illustrated_confirm_event(event)
        if self._preset_overlay_open:
            return self._handle_preset_overlay_event(event)
        if (
            not self.overlay_open
            and not self._idle_settings.open
            and event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.preset_rect.collidepoint(event.pos)
        ):
            self._open_preset_overlay()
            return False
        return super().handle_event(event)

    def _draw_preset_overlay(self, surface) -> None:
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill((2, 4, 10, 190))
        surface.blit(dim, (0, 0))
        margin_y = max(16, int(self.height * 0.055))
        panel = pygame.Rect(
            self.margin_x,
            margin_y,
            self.width - self.margin_x * 2,
            self.height - margin_y * 2,
        )
        self._preset_panel = panel
        radius = max(8, int(14 * self.scale))
        pygame.draw.rect(surface, (12, 18, 36), panel, border_radius=radius)
        pygame.draw.rect(
            surface, LINE, panel, max(1, int(2 * self.scale)), border_radius=radius
        )

        title_font = self.header_font
        title_h = 24
        if title_font is not None:
            rendered = title_font.render("CHOOSE ADVENTURE", True, ACCENT)
            title_h = rendered.get_height()
            surface.blit(
                rendered,
                (panel.x + self.pad_x * 2, panel.y + max(10, int(12 * self.scale))),
            )
        footer_h = 14
        if self.hint_font is not None:
            footer = "Click/Enter: start new adventure   ↑/↓ or wheel: select   Esc: close"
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
            14, int(20 * self.scale)
        )
        list_bottom = panel.bottom - max(footer_h, 20) - max(4, int(6 * self.scale))
        row_h = max(46, int(self.unit * 0.110))
        visible = max(1, (list_bottom - list_top) // row_h)
        self._preset_visible = visible
        total = len(TEXT_ADVENTURE_PRESETS)
        self._preset_selected = max(0, min(total - 1, self._preset_selected))
        max_scroll = max(0, total - visible)
        self._preset_scroll = max(0, min(max_scroll, self._preset_scroll))
        self._preset_rows = []
        row_radius = max(5, int(8 * self.scale))
        for i in range(visible):
            index = self._preset_scroll + i
            if index >= total:
                break
            preset = TEXT_ADVENTURE_PRESETS[index]
            row_rect = pygame.Rect(
                panel.x + self.pad_x,
                list_top + i * row_h,
                panel.width - self.pad_x * 2,
                row_h - max(4, int(5 * self.scale)),
            )
            selected = index == self._preset_selected
            active = preset["id"] == self._requested_preset
            pygame.draw.rect(
                surface,
                ROW_SELECTED if selected else ROW_BG,
                row_rect,
                border_radius=row_radius,
            )
            if selected or active:
                pygame.draw.rect(
                    surface,
                    ACCENT if selected else LINE,
                    row_rect,
                    max(1, int(1 * self.scale)),
                    border_radius=row_radius,
                )
            if self.msg_font is not None:
                name = preset["name"]
                if active:
                    name += "  (current)"
                rendered = self.msg_font.render(name, True, TEXT)
                surface.blit(
                    rendered,
                    (row_rect.x + self.pad_x, row_rect.y + max(4, int(5 * self.scale))),
                )
            if self.hint_font is not None:
                tagline = preset.get("tagline", "")
                max_w = row_rect.width - self.pad_x * 2
                while len(tagline) > 4 and self.hint_font.size(tagline)[0] > max_w:
                    tagline = tagline[:-4].rstrip() + "..."
                rendered = self.hint_font.render(tagline, True, DIM)
                surface.blit(
                    rendered,
                    (
                        row_rect.x + self.pad_x,
                        row_rect.bottom - rendered.get_height() - max(3, int(4 * self.scale)),
                    ),
                )
            self._preset_rows.append((row_rect, index))

    def _draw_illustrated_confirm(self, surface) -> None:
        theme = ui_theme.get_theme(getattr(self, "theme_id", "default"))
        dim = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        dim.fill(theme["overlay_dim"])
        surface.blit(dim, (0, 0))

        panel_w = min(self.width - self.margin_x * 2, max(420, int(self.width * 0.78)))
        panel_h = min(self.height - 60, max(210, int(self.unit * 0.56)))
        panel = pygame.Rect(0, 0, panel_w, panel_h)
        panel.center = (self.width // 2, self.height // 2)
        self._illustrated_confirm_panel = panel
        radius = max(8, int(14 * self.scale))
        pygame.draw.rect(surface, theme["panel_bg"], panel, border_radius=radius)
        pygame.draw.rect(
            surface,
            theme["line"],
            panel,
            max(1, int(2 * self.scale)),
            border_radius=radius,
        )

        pad = max(14, int(18 * self.scale))
        y = panel.y + pad
        title = "ILLUSTRATED ADVENTURE"
        if self.header_font is not None:
            rendered = self.header_font.render(title, True, theme["accent"])
            surface.blit(rendered, rendered.get_rect(midtop=(panel.centerx, y)))
            y += rendered.get_height() + max(8, int(10 * self.scale))

        meta_name = meta_model_name(self.meta_model)
        lines = [
            f"1 paid image per turn via Meta {meta_name}.",
            "Approx. ~$0.01/image. Provider charges may apply.",
            f"Story: {self._provider_indicator_text(False)}  |  "
            f"Images: META · {meta_name.upper()}",
        ]
        body_font = self.msg_font
        if body_font is not None:
            max_w = panel.width - pad * 2
            for text in lines:
                for line in self._wrap(text, body_font, max_w):
                    rendered = body_font.render(line, True, theme["text"])
                    surface.blit(
                        rendered, rendered.get_rect(midtop=(panel.centerx, y))
                    )
                    y += self.line_h
                y += max(2, int(4 * self.scale))

        button_h = max(28, int(self.unit * 0.062))
        button_pad = max(10, int(14 * self.scale))
        button_font = self.button_font
        cancel_label = "CANCEL"
        continue_label = "CONTINUE"
        cancel_w = max(
            78,
            (button_font.size(cancel_label)[0] if button_font else 60)
            + button_pad * 2,
        )
        continue_w = max(
            88,
            (button_font.size(continue_label)[0] if button_font else 72)
            + button_pad * 2,
        )
        button_gap = max(10, int(12 * self.scale))
        button_y = panel.bottom - pad - button_h
        continue_rect = pygame.Rect(
            panel.right - pad - continue_w,
            button_y,
            continue_w,
            button_h,
        )
        cancel_rect = pygame.Rect(
            continue_rect.x - button_gap - cancel_w,
            button_y,
            cancel_w,
            button_h,
        )
        self._illustrated_confirm_cancel = cancel_rect
        self._illustrated_confirm_continue = continue_rect
        btn_radius = max(5, int(8 * self.scale))
        for rect, label, accent in (
            (cancel_rect, cancel_label, False),
            (continue_rect, continue_label, True),
        ):
            bg = theme["button_accent_bg"] if accent else theme["button_bg"]
            border = theme["accent"] if accent else theme["line"]
            fg = theme["accent"] if accent else theme["text"]
            pygame.draw.rect(surface, bg, rect, border_radius=btn_radius)
            pygame.draw.rect(
                surface,
                border,
                rect,
                max(1, int(1 * self.scale)),
                border_radius=btn_radius,
            )
            if button_font is not None:
                rendered = button_font.render(label, True, fg)
                surface.blit(rendered, rendered.get_rect(center=rect.center))
        if self.hint_font is not None:
            hint = "Enter: continue   Esc: cancel"
            rendered = self.hint_font.render(hint, True, theme["dim"])
            surface.blit(
                rendered,
                (
                    panel.x + pad,
                    button_y + (button_h - rendered.get_height()) // 2,
                ),
            )

    def draw(self, surface: pygame.Surface) -> None:
        super().draw(surface)
        if self._preset_overlay_open:
            self._draw_preset_overlay(surface)
        if self._illustrated_confirm_open:
            self._draw_illustrated_confirm(surface)
