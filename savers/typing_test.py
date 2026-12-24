#!/usr/bin/env python3
"""Interactive Typing Speed Test screensaver.

Type the displayed passage as quickly and accurately as you can. Live WPM,
today's best WPM, and the all-time best WPM are shown on screen. Stats are
stored in ~/.local/state/system-screensaver/typing_stats.json.

Controls:
- Type the passage to start; Backspace fixes mistakes
- Tab: new passage
- Enter (after finishing): next test
- Esc: exit the screensaver
"""

from __future__ import annotations

import datetime
import json
import random
import time

import pygame

import config as appconfig

# An offline bank of original practice sentences. Passages are assembled from
# two or three random sentences, avoiding recent repeats.
SENTENCES = [
    "The morning light slipped through the blinds and painted stripes across the floor.",
    "A small brown dog chased its shadow along the warm pavement without a care.",
    "Fresh coffee smells like a promise that the day might actually go well.",
    "The old clock on the wall ticked louder whenever the house grew quiet.",
    "She packed a notebook, two apples, and a map before heading out the door.",
    "Rain tapped on the window like a patient friend waiting to be invited in.",
    "The train rolled past fields of gold and disappeared into a tunnel of trees.",
    "Every good idea starts as a messy sketch on the back of a receipt.",
    "He balanced three books and a mug while trying not to wake the cat.",
    "The library smelled of paper and dust, and nobody wanted to leave.",
    "A bright red kite danced above the hill while children laughed below.",
    "You can learn a lot about a person by watching how they treat waiters.",
    "The garden gate creaked, announcing visitors long before they arrived.",
    "A thunderstorm rolled across the valley and turned the sky a deep violet.",
    "She solved the puzzle in ten minutes and immediately asked for another.",
    "The bakery on the corner opens early and sells out before nine.",
    "Snow fell quietly all night and erased every footprint from the yard.",
    "A good playlist can make an ordinary commute feel like a tiny adventure.",
    "He drew a map of an imaginary island and labeled every hidden cove.",
    "The ocean keeps its secrets well beneath a restless silver surface.",
    "Practice does not make perfect, but it does make progress easier to see.",
    "The bicycle leaned against the fence with one flat tire and plenty of memories.",
    "A warm bowl of soup is often the best answer to a cold evening.",
    "They planted a row of sunflowers along the path to surprise the neighbors.",
    "The museum was quiet except for the soft footsteps of curious visitors.",
    "She wrote three letters, sealed them carefully, and walked to the post office.",
    "The first star appeared just as the streetlights flickered to life.",
    "A tidy desk is nice, but a desk with a few books feels lived in.",
    "He fixed the squeaky hinge with a drop of oil and a steady hand.",
    "The concert ended with fireworks, cheering, and a very long walk home.",
    "Autumn leaves crunched underfoot and filled the air with a sweet dry scent.",
    "She turned the page and discovered a map folded neatly inside the cover.",
    "The river curved around the mountain like a silver ribbon dropped on green cloth.",
    "Small habits repeated daily can quietly change the direction of a whole year.",
    "He whistled an old tune while washing the dishes and watching the sunset.",
    "The market was crowded with fruit stalls, bright lanterns, and friendly shouting.",
    "A sudden breeze lifted the curtains and scattered papers across the wooden table.",
    "They built a fort from blankets and spent the afternoon reading comic books.",
    "The lighthouse beam swept across the dark water in slow, steady circles.",
    "She remembered the recipe by heart, though she never measured anything exactly.",
    "A long walk without headphones can reveal sounds you had forgotten existed.",
    "The train station was nearly empty except for a sleeping cat and one vendor.",
    "He examined the broken watch closely and declared that it only needed patience.",
    "A jar of shells on the windowsill reminds her of summers spent by the sea.",
    "The professor paused, smiled, and asked the class a question nobody expected.",
    "They painted the kitchen yellow and immediately felt warmer in the mornings.",
    "A small act of kindness can echo farther than anyone ever realizes.",
    "The robot vacuum mapped the living room and then missed the same corner twice.",
    "She caught the last bus by sprinting three blocks in a light drizzle.",
    "A handwritten note tucked into a lunch bag can brighten an entire afternoon.",
    "The mountain trail was steep, but the view at the top made every step worthwhile.",
    "He learned to juggle two oranges before breakfast and three by the weekend.",
    "The bookstore cat supervised every customer from a stack of unsold novels.",
    "Late at night the radio played soft jazz that made the city feel less lonely.",
    "They spent the rainy afternoon assembling a puzzle with a missing center piece.",
    "A fresh notebook always feels like the first page of a story waiting to happen.",
    "The ferry crossed the bay in twenty minutes while gulls followed in a long line.",
    "She organized her tools by color, which made the workshop look both silly and efficient.",
    "The spark from a campfire drifted upward and vanished into the dark pine trees.",
    "You do not need a new year to start a new habit; any Tuesday will do.",
    "He planted a tiny lemon tree in a pot and gave it a name and a schedule.",
    "The trail markers were simple painted stones, but they never pointed the wrong way.",
    "A soft blanket, a good book, and rain outside make a nearly perfect evening.",
    "They watched the hot air balloon slowly rise above the morning mist.",
    "The baker dusted flour from her hands and handed over a loaf still warm.",
    "A clear night sky in the countryside makes the city feel very far away.",
    "She repaired the old radio and listened to stations from across the ocean.",
    "The chess game lasted three hours until both players agreed to call it a draw.",
    "A pot of basil on the sill can turn a plain kitchen into something cheerful.",
    "He took the long way home because the sunset looked too good to miss.",
    "The school bell rang and a wave of backpacks spilled into the sunny courtyard.",
    "A simple wooden bench near the pond is the most popular seat in the park.",
    "She saved every ticket stub and kept them in a small tin box under her bed.",
    "The wind carried the smell of rain across the field minutes before it arrived.",
    "Learning a new language is mostly a matter of showing up and being patient.",
    "They shared one umbrella and arrived soaked anyway, laughing all the way home.",
    "The old bridge crossed the creek on mossy stones that looked ready to retire.",
    "A list of small goals is often easier to finish than one enormous resolution.",
    "The sunrise turned the clouds pink, orange, and finally a pale warm gold.",
    "He filled the bird feeder each morning and kept a notebook of frequent visitors.",
    "She baked bread for the first time and celebrated by eating half the loaf.",
    "The skateboarder rolled down the ramp, spun once, and landed with a quiet thud.",
    "A long drive at dusk pairs well with old songs and an open stretch of highway.",
    "The hardware store smells like sawdust and possibility for anyone with a plan.",
    "They arranged the stones in a spiral and waited to see what would wander through.",
    "A bright idea is useless until you write it down and give it a first step.",
    "The clock tower struck noon and half the square looked up at the same moment.",
    "She discovered a shortcut across the park that saved seven minutes every day.",
    "The cat claimed the empty box immediately and ignored the expensive new bed.",
    "He built a tiny bookshelf from scrap wood and was prouder than an architect.",
    "A quiet library corner and a rainy afternoon are a match made in heaven.",
    "They packed sandwiches and drove to the lake just to watch the sky change.",
    "The garden hose leaked, so the children invented a game around the puddles.",
    "A good pair of shoes and a little curiosity can turn errands into exploring.",
    "The mountain road wound around a dozen turns before opening onto a wide view.",
    "She wrote a song about traffic lights and somehow made them sound romantic.",
    "The pine trees whispered together while the campfire crackled and popped.",
    "He put the final piece in place, stepped back, and smiled at the whole picture.",
    "A clean window lets in more than light; it invites the afternoon indoors.",
    "They spent the afternoon building a sandcastle that lasted until the evening tide.",
    "The neighborhood cat visits every porch with the confidence of a mayor.",
    "A small calendar on the wall keeps appointments and big dreams from getting lost.",
    "She found a four leaf clover and pressed it carefully inside her favorite book.",
    "The bus driver knew everyone by name and always waited that extra second.",
    "A warm breeze on a February afternoon feels like a secret gift in the mail.",
    "He tried to explain the rules of cricket to his dog, who remained unimpressed.",
    "The pottery wheel spun smoothly as the clay slowly became a small blue bowl.",
    "They left early enough to watch the fog lift off the harbor at dawn.",
    "A well placed lamp can turn a dark corner into the best seat in the house.",
    "The guitarist practiced the same four bars until they sounded like one breath.",
    "She packed a picnic for two, but three friends and a friendly dog showed up.",
    "The ferry deck was cold and windy, and the view kept everyone standing there.",
    "He kept a small jar of pens at the door because good ideas always show up late.",
    "A hard puzzle solved slowly feels better than an easy one solved in a blink.",
    "The horses in the field lifted their heads as the morning train rumbled past.",
    "They painted a mural on the garage door and accidentally started a block trend.",
    "A reliable umbrella is hard to find and impossible to appreciate until it rains.",
    "The frog on the lily pad stared at the falling leaf as if waiting for a speech.",
    "She turned a forgotten alley into a tiny garden with borrowed pots and wild seeds.",
    "The sound of distant thunder made the dog hide behind the couch like a spy.",
    "A simple tool kept in good condition can outlast three fancy replacements.",
    "He wrote a note to his future self and hid it where only he would look.",
    "The snowplow rumbled past at dawn, leaving a clean path and a wall of white.",
    "They agreed to meet at the fountain, which was helpful because neither had a watch.",
    "A good question is often worth more than a fast answer on a difficult problem.",
]

THEME = {
    "bg_top": (10, 14, 32),
    "bg_bottom": (26, 18, 48),
    "panel": (16, 21, 43),
    "panel_border": (74, 94, 166),
    "text": (232, 236, 250),
    "dim": (146, 160, 198),
    "untyped": (176, 186, 214),
    "correct": (126, 246, 164),
    "incorrect": (255, 112, 112),
    "accent": (112, 198, 255),
    "gold": (255, 214, 110),
    "good": (132, 255, 160),
    "panel_shade": (12, 16, 34),
}


class TypingTest:
    """Interactive typing speed test with daily and all-time best tracking."""

    interactive = True

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.unit = min(width, height)
        self.scale = max(0.5, self.unit / 480.0)

        self.bg = self._build_background()
        self.font_title = self._make_font(max(14, int(self.unit * 0.048)), bold=True)
        self.font_subtitle = self._make_font(max(10, int(self.unit * 0.024)), bold=False)
        self.font_stat_label = self._make_font(max(9, int(self.unit * 0.019)), bold=True)
        self.font_stat_value = self._make_font(max(13, int(self.unit * 0.042)), bold=True)
        self.font_passage = self._make_font(max(14, int(self.unit * 0.037)), bold=False)
        self.font_hint = self._make_font(max(10, int(self.unit * 0.024)), bold=False)
        self.font_live = self._make_font(max(11, int(self.unit * 0.026)), bold=True)
        self.font_big = self._make_font(max(28, int(self.unit * 0.15)), bold=True)
        self.font_button = self._make_font(max(12, int(self.unit * 0.03)), bold=True)

        self.passage = ""
        self.lines: list[tuple[int, int]] = []
        self.typed: list[str] = []
        self.mode = "ready"
        self.start_time: float | None = None
        self.result: dict | None = None
        self.glyph_cache: dict[tuple[str, tuple[int, int, int]], pygame.Surface] = {}
        self.recent_sentences: list[int] = []
        self.button_rect: pygame.Rect | None = None

        self.today = datetime.date.today().isoformat()
        self.daily_best = 0.0
        self.daily_accuracy = 0.0
        self.daily_tests = 0
        self.all_time_best = 0.0
        self.all_time_accuracy = 0.0
        self.all_time_date = ""
        self._load_stats()
        self._new_test()

        try:
            pygame.key.set_repeat(0)
        except Exception:
            pass

    # --- setup helpers ---
    def _build_background(self) -> pygame.Surface:
        bg = pygame.Surface((self.width, self.height))
        bands = 32
        top = THEME["bg_top"]
        bottom = THEME["bg_bottom"]
        for band in range(bands):
            t = band / max(1, bands - 1)
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            y0 = band * self.height // bands
            y1 = (band + 1) * self.height // bands
            pygame.draw.rect(bg, color, pygame.Rect(0, y0, self.width, y1 - y0))

        # Subtle decorative dots in the corners.
        dot = (34, 44, 82)
        step = max(24, int(42 * self.scale))
        for row in range(0, self.height, step):
            for col in range(0, self.width, step):
                if row < self.height * 0.22 or row > self.height * 0.82:
                    pygame.draw.circle(bg, dot, (col + step // 2, row + step // 2), 1)
        return bg

    def _make_font(self, size: int, bold: bool = False):
        try:
            pygame.font.init()
            return pygame.font.SysFont("dejavusansmono,monospace", size, bold=bold)
        except Exception:
            try:
                return pygame.font.Font(None, size)
            except Exception:
                return None

    # --- passages ---
    def _pick_sentence_index(self) -> int:
        candidates = [i for i in range(len(SENTENCES)) if i not in self.recent_sentences]
        if not candidates:
            self.recent_sentences.clear()
            candidates = list(range(len(SENTENCES)))
        index = random.choice(candidates)
        self.recent_sentences.append(index)
        if len(self.recent_sentences) > 12:
            self.recent_sentences.pop(0)
        return index

    def _make_passage(self) -> str:
        parts = [SENTENCES[self._pick_sentence_index()]]
        words = len(parts[0].split())
        while words < 24 and len(parts) < 3:
            sentence = SENTENCES[self._pick_sentence_index()]
            parts.append(sentence)
            words += len(sentence.split())
        return " ".join(parts)

    def _wrap_passage(self, text: str, font, max_width: int) -> list[tuple[int, int]]:
        lines: list[tuple[int, int]] = []
        n = len(text)
        start = 0
        while start < n:
            lo, hi = start + 1, n
            best = start + 1
            while lo <= hi:
                mid = (lo + hi) // 2
                if font.size(text[start:mid])[0] <= max_width:
                    best = mid
                    lo = mid + 1
                else:
                    hi = mid - 1
            end = best
            if end < n:
                space = text.rfind(" ", start, end)
                if space > start:
                    end = space + 1
            lines.append((start, end))
            start = end
        return lines

    def _layout_passage(self) -> None:
        margin = int(self.width * 0.06)
        max_width = max(80, self.width - margin * 2)
        if self.font_passage is None:
            self.lines = [(0, len(self.passage))]
        else:
            self.lines = self._wrap_passage(self.passage, self.font_passage, max_width)
        self.glyph_cache.clear()

    def _new_test(self) -> None:
        self.passage = self._make_passage()
        self.typed = []
        self.mode = "ready"
        self.start_time = None
        self.result = None
        self.button_rect = None
        self._layout_passage()

    # --- stats persistence ---
    def _default_stats(self) -> dict:
        return {
            "daily": {"date": self.today, "wpm": 0.0, "accuracy": 0.0, "tests": 0},
            "all_time": {"wpm": 0.0, "accuracy": 0.0, "date": ""},
        }

    def _load_stats(self) -> None:
        data = None
        try:
            raw = json.loads(appconfig.TYPING_STATS_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data = raw
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            data = None
        if not isinstance(data, dict):
            data = self._default_stats()

        daily = data.get("daily")
        if isinstance(daily, dict):
            if daily.get("date") == self.today:
                self.daily_best = self._as_float(daily.get("wpm"))
                self.daily_accuracy = self._as_float(daily.get("accuracy"))
                try:
                    self.daily_tests = max(0, int(daily.get("tests", 0)))
                except (TypeError, ValueError):
                    self.daily_tests = 0

        all_time = data.get("all_time")
        if isinstance(all_time, dict):
            self.all_time_best = self._as_float(all_time.get("wpm"))
            self.all_time_accuracy = self._as_float(all_time.get("accuracy"))
            self.all_time_date = str(all_time.get("date", "") or "")

    @staticmethod
    def _as_float(value) -> float:
        try:
            return max(0.0, float(value))
        except (TypeError, ValueError):
            return 0.0

    def _save_stats(self) -> None:
        data = {
            "daily": {
                "date": self.today,
                "wpm": round(self.daily_best, 2),
                "accuracy": round(self.daily_accuracy, 2),
                "tests": self.daily_tests,
            },
            "all_time": {
                "wpm": round(self.all_time_best, 2),
                "accuracy": round(self.all_time_accuracy, 2),
                "date": self.all_time_date,
            },
        }
        try:
            appconfig.ensure_state_dir()
            path = appconfig.TYPING_STATS_PATH
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass

    def _refresh_day(self) -> None:
        today = datetime.date.today().isoformat()
        if today != self.today:
            self.today = today
            self.daily_best = 0.0
            self.daily_accuracy = 0.0
            self.daily_tests = 0

    # --- typing logic ---
    def _start_typing(self) -> None:
        self.mode = "typing"
        self.start_time = time.monotonic()

    def _append_char(self, ch: str) -> None:
        if self.mode == "ready":
            self._start_typing()
        if self.mode != "typing":
            return
        if len(self.typed) >= len(self.passage):
            return
        self.typed.append(ch)
        if len(self.typed) == len(self.passage):
            self._finish_test()

    def _backspace(self) -> None:
        if self.mode == "typing" and self.typed:
            self.typed.pop()

    def _finish_test(self) -> None:
        self._refresh_day()
        typed_text = "".join(self.typed)
        elapsed = max(0.05, time.monotonic() - (self.start_time or time.monotonic()))
        correct = sum(
            1
            for i, ch in enumerate(typed_text)
            if i < len(self.passage) and ch == self.passage[i]
        )
        total = len(self.passage)
        wpm = (correct / 5.0) / (elapsed / 60.0) if elapsed > 0 else 0.0
        accuracy = (correct / max(1, total)) * 100.0

        new_daily = False
        new_all_time = False
        self.daily_tests += 1
        if wpm > self.daily_best:
            self.daily_best = wpm
            self.daily_accuracy = accuracy
            new_daily = True
        if wpm > self.all_time_best:
            self.all_time_best = wpm
            self.all_time_accuracy = accuracy
            self.all_time_date = self.today
            new_all_time = True
        self._save_stats()

        self.result = {
            "wpm": wpm,
            "accuracy": accuracy,
            "elapsed": elapsed,
            "correct": correct,
            "total": total,
            "errors": len(self.typed) - correct,
            "new_daily": new_daily,
            "new_all_time": new_all_time,
        }
        self.mode = "done"

    def _current_card_metrics(self) -> tuple[float, float, bool]:
        if self.mode == "done" and self.result is not None:
            return self.result["wpm"], self.result["accuracy"], True
        if self.mode == "typing":
            wpm, accuracy, _elapsed = self._live_metrics()
            return wpm, accuracy, True
        return 0.0, 0.0, False

    def _live_metrics(self) -> tuple[float, float, float]:
        elapsed = 0.0
        if self.start_time is not None:
            elapsed = max(0.0, time.monotonic() - self.start_time)
        typed_text = "".join(self.typed)
        correct = sum(
            1
            for i, ch in enumerate(typed_text)
            if i < len(self.passage) and ch == self.passage[i]
        )
        wpm = 0.0
        if elapsed > 0.25:
            wpm = (correct / 5.0) / (elapsed / 60.0)
        accuracy = 0.0
        if typed_text:
            accuracy = (correct / len(typed_text)) * 100.0
        return wpm, accuracy, elapsed

    # --- events ---
    def handle_event(self, event) -> bool:
        """Return True to exit the screensaver (ESC)."""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return True

            if self.mode == "done":
                if event.key in (
                    pygame.K_RETURN,
                    pygame.K_KP_ENTER,
                    pygame.K_SPACE,
                    pygame.K_TAB,
                ):
                    self._new_test()
                return False

            if event.key == pygame.K_TAB:
                self._new_test()
                return False
            if event.key == pygame.K_BACKSPACE:
                self._backspace()
                return False

            ch = event.unicode
            if ch and ch.isprintable() and self.font_passage is not None:
                if self.mode == "ready" and ch == " ":
                    return False
                self._append_char(ch)
            return False

        if event.type == pygame.MOUSEBUTTONDOWN:
            if (
                event.button == 1
                and self.mode == "done"
                and self.button_rect is not None
                and self.button_rect.collidepoint(event.pos)
            ):
                self._new_test()
            return False
        return False

    # --- update ---
    def update(self, dt: float | None = None) -> None:  # noqa: ARG002
        self._refresh_day()

    # --- drawing helpers ---
    def _text(self, target, text, x, y, font, color, anchor="topleft") -> pygame.Rect | None:
        if font is None:
            return None
        surf = font.render(text, True, color)
        rect = surf.get_rect()
        setattr(rect, anchor, (int(x), int(y)))
        target.blit(surf, rect)
        return rect

    def _draw_panel(self, target, rect: pygame.Rect, radius: int | None = None) -> None:
        if radius is None:
            radius = max(4, int(10 * self.scale))
        pygame.draw.rect(target, THEME["panel"], rect, border_radius=radius)
        pygame.draw.rect(
            target, THEME["panel_border"], rect, max(1, int(2 * self.scale)), border_radius=radius
        )

    def _glyph(self, ch: str, color) -> pygame.Surface | None:
        if self.font_passage is None:
            return None
        key = (ch, color)
        surf = self.glyph_cache.get(key)
        if surf is None:
            surf = self.font_passage.render(ch, True, color)
            self.glyph_cache[key] = surf
        return surf

    # --- drawing ---
    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.bg, (0, 0))
        margin = int(self.width * 0.06)
        top = int(self.height * 0.065)

        # Header.
        title = "TYPING SPEED TEST"
        subtitle = "Type as fast and accurately as you can"
        self._text(surface, title, margin, top, self.font_title, THEME["text"])
        title_h = self.font_title.get_height() if self.font_title else 28
        self._text(
            surface,
            subtitle,
            margin,
            top + title_h + int(4 * self.scale),
            self.font_subtitle,
            THEME["dim"],
        )

        # Stat cards on the right: current, today's best, all-time best.
        title_w = self.font_title.size(title)[0] if self.font_title else 320
        subtitle_w = self.font_subtitle.size(subtitle)[0] if self.font_subtitle else 320
        left_w = max(title_w, subtitle_w)
        zone_gap = max(10, int(self.width * 0.026))
        card_gap = max(6, int(8 * self.scale))
        available = self.width - margin * 2 - left_w - zone_gap - card_gap * 2
        card_w = max(84, min(int(self.width * 0.17), available // 3))
        card_h = max(64, int(self.unit * 0.14))

        current_wpm, current_acc, current_has = self._current_card_metrics()
        cards = [
            ("CURRENT", current_wpm, current_acc, current_has),
            ("TODAY'S BEST", self.daily_best, self.daily_accuracy, self.daily_best > 0),
            ("ALL-TIME BEST", self.all_time_best, self.all_time_accuracy, self.all_time_best > 0),
        ]
        right_x = self.width - margin
        for label, value, accuracy, has_data in reversed(cards):
            rect = pygame.Rect(right_x - card_w, top, card_w, card_h)
            self._draw_panel(surface, rect)
            self._text(
                surface,
                label,
                rect.centerx,
                rect.top + int(rect.height * 0.07),
                self.font_stat_label,
                THEME["dim"],
                anchor="midtop",
            )
            value_text = f"{value:.0f} WPM" if has_data else "-- WPM"
            if not has_data:
                value_color = THEME["dim"]
            elif label == "CURRENT":
                value_color = THEME["accent"]
            else:
                value_color = THEME["gold"]
            self._text(
                surface,
                value_text,
                rect.centerx,
                rect.top + int(rect.height * 0.29),
                self.font_stat_value,
                value_color,
                anchor="midtop",
            )
            acc_text = f"ACC {accuracy:.1f}%" if has_data else "ACC --"
            self._text(
                surface,
                acc_text,
                rect.centerx,
                rect.top + int(rect.height * 0.68),
                self.font_hint,
                THEME["good"] if has_data else THEME["dim"],
                anchor="midtop",
            )
            right_x -= card_w + card_gap

        # Passage layout, vertically centered in the space below the header.
        line_h = max(22, int(self.unit * 0.06))
        margin_x = margin
        total_lines = max(1, len(self.lines))
        hint_h = self.font_hint.get_height() if self.font_hint else 18
        live_gap = int(self.height * 0.05)
        area_top = top + card_h + int(self.height * 0.07)
        area_bottom = self.height - int(self.height * 0.10)
        block_h = total_lines * line_h + live_gap + max(live_gap // 2, hint_h)
        passage_top = area_top + max(0, (area_bottom - area_top - block_h) // 2)
        stats_y = passage_top + total_lines * line_h + live_gap

        char_w = 0
        if self.font_passage is not None:
            char_w = max(1, self.font_passage.size("M")[0])
        typed_len = len(self.typed)
        now = time.monotonic()
        cursor_on = (now % 1.0) < 0.55

        for line_index, (start, end) in enumerate(self.lines if self.mode != "done" else []):
            y = passage_top + line_index * line_h
            for i in range(start, end):
                target_ch = self.passage[i]
                x = margin_x + (i - start) * char_w
                if i < typed_len:
                    typed_ch = self.typed[i]
                    if typed_ch == target_ch:
                        color = THEME["correct"]
                    else:
                        color = THEME["incorrect"]
                        # Show a red mark when the mistaken character is a space
                        # or the expected character is a space.
                        if target_ch == " " or typed_ch == " ":
                            bar_h = max(2, int(3 * self.scale))
                            pygame.draw.rect(
                                surface,
                                THEME["incorrect"],
                                pygame.Rect(x, y + line_h - bar_h - int(4 * self.scale), char_w, bar_h),
                            )
                    if typed_ch != " ":
                        glyph = self._glyph(typed_ch, color)
                        if glyph is not None:
                            surface.blit(glyph, (x, y))
                    elif target_ch != " ":
                        # Mistyped space over a visible character: show the
                        # expected letter dimmed with a red underline.
                        glyph = self._glyph(target_ch, (120, 70, 80))
                        if glyph is not None:
                            surface.blit(glyph, (x, y))
                else:
                    if i == typed_len and self.mode in ("ready", "typing") and cursor_on:
                        cursor_w = max(2, int(char_w * 0.14))
                        pygame.draw.rect(
                            surface,
                            THEME["accent"],
                            pygame.Rect(x, y + int(2 * self.scale), cursor_w, line_h - int(6 * self.scale)),
                        )
                    if target_ch != " ":
                        glyph = self._glyph(target_ch, THEME["untyped"])
                        if glyph is not None:
                            surface.blit(glyph, (x, y))

        # Live metrics / hint below the passage.
        if self.mode == "typing":
            wpm, acc, elapsed = self._live_metrics()
            mm = int(elapsed) // 60
            ss = int(elapsed) % 60
            live = f"WPM {wpm:5.1f}    ACC {acc:5.1f}%    TIME {mm:02d}:{ss:02d}"
            self._text(surface, live, margin, stats_y, self.font_live, THEME["accent"])
        elif self.mode == "ready":
            hint = "Start typing to begin   |   Tab: new passage   |   Esc: exit"
            self._text(surface, hint, margin, stats_y, self.font_hint, THEME["dim"])

        if self.mode == "done":
            self._draw_result(surface)
        else:
            self.button_rect = None
            # Small footer hint.
            footer = "Esc: exit"
            self._text(
                surface,
                footer,
                self.width - margin,
                self.height - int(self.height * 0.055),
                self.font_hint,
                THEME["dim"],
                anchor="topright",
            )

    def _draw_result(self, surface: pygame.Surface) -> None:
        if self.result is None:
            return
        result = self.result

        margin = int(self.width * 0.06)
        header_top = int(self.height * 0.065)
        card_h = max(64, int(self.unit * 0.14))
        panel_top_limit = header_top + card_h + int(self.height * 0.02)
        panel_w = min(int(self.width * 0.62), int(self.unit * 1.9))
        panel_h = min(
            int(self.height * 0.68),
            self.height - panel_top_limit - int(self.height * 0.03),
        )
        panel = pygame.Rect(
            (self.width - panel_w) // 2,
            max(panel_top_limit, (self.height - panel_h) // 2),
            panel_w,
            panel_h,
        )
        self._draw_panel(surface, panel)
        cx = panel.centerx

        def font_height(font):
            return font.get_height() if font is not None else 18

        y = panel.top + int(panel.height * 0.06)

        self._text(
            surface,
            "TEST COMPLETE",
            cx,
            y,
            self.font_live,
            THEME["accent"],
            anchor="midtop",
        )
        y += font_height(self.font_live) + int(panel.height * 0.015)

        self._text(
            surface,
            f"{result['wpm']:.0f}",
            cx,
            y,
            self.font_big,
            THEME["gold"],
            anchor="midtop",
        )
        y += font_height(self.font_big) + int(panel.height * 0.005)

        self._text(
            surface,
            "WPM",
            cx,
            y,
            self.font_live,
            THEME["dim"],
            anchor="midtop",
        )
        y += font_height(self.font_live) + int(panel.height * 0.032)

        details = (
            f"Accuracy {result['accuracy']:.1f}%    "
            f"Time {result['elapsed']:.1f}s    "
            f"Chars {result['correct']}/{result['total']}"
        )
        self._text(surface, details, cx, y, self.font_hint, THEME["text"], anchor="midtop")
        y += font_height(self.font_hint) + int(panel.height * 0.022)

        if result["new_all_time"]:
            badge = "NEW ALL-TIME BEST!"
            badge_color = THEME["gold"]
        elif result["new_daily"]:
            badge = "NEW TODAY'S BEST!"
            badge_color = THEME["good"]
        else:
            badge = ""
            badge_color = THEME["good"]
        if badge:
            self._text(
                surface, badge, cx, y, self.font_live, badge_color, anchor="midtop"
            )
            y += font_height(self.font_live) + int(panel.height * 0.014)

        best_line = (
            f"Today: {self.daily_best:.0f} WPM ({self.daily_accuracy:.1f}%)    |    "
            f"All-time: {self.all_time_best:.0f} WPM ({self.all_time_accuracy:.1f}%)"
        )
        self._text(surface, best_line, cx, y, self.font_hint, THEME["dim"], anchor="midtop")
        y += font_height(self.font_hint)

        hint_h = font_height(self.font_hint)
        hint_y = panel.bottom - int(panel.height * 0.075)
        button_w = min(int(panel.width * 0.5), max(140, int(self.unit * 0.42)))
        button_h = max(26, int(self.unit * 0.065))
        button_bottom = hint_y - max(4, int(panel.height * 0.02))
        button_top = button_bottom - button_h
        min_top = y + int(panel.height * 0.015)
        if button_top < min_top:
            button_h = max(22, button_h - (min_top - button_top))
            button_top = button_bottom - button_h
        button = pygame.Rect(
            cx - button_w // 2, button_top, button_w, button_h
        )
        self.button_rect = button
        pygame.draw.rect(surface, THEME["accent"], button, border_radius=button_h // 2)
        self._text(
            surface,
            "NEXT TEST (Enter)",
            button.centerx,
            button.centery,
            self.font_button,
            THEME["panel_shade"],
            anchor="center",
        )
        self._text(
            surface,
            "Esc: exit",
            cx,
            hint_y,
            self.font_hint,
            THEME["dim"],
            anchor="midtop",
        )
