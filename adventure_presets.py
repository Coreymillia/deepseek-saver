#!/usr/bin/env python3
"""Choose-your-own-adventure presets for the DeepSeek/Groq Adventure mode.

Ported from DaliCam's Word Games & Stories presets. Every preset starts with a
short setup survey so the player can steer the genre, setting, and difficulty
before the story begins. Illustrated Adventure also requests one Meta-generated
illustration per gameplay turn.
"""

from __future__ import annotations

_SETUP_TAIL = (
    "\nType your answers in one message and the adventure begins."
)

_CHOICE_SETUP_TAIL = (
    "\nType your answers in one message and the adventure begins."
    "\nAfter setup, every reply ends with numbered choices — reply with a "
    "number or type anything else to steer the story."
)

_ADVENTURE_SETUP_RULE = (
    "A short setup questionnaire has already been shown to the player by the app "
    "before play; that setup message may appear in the conversation history. "
    "Do NOT repeat, rewrite, or ask the setup questionnaire again. Once the player "
    "answers the setup questions, treat setup as complete immediately and begin "
    "the adventure with a vivid opening scene in second person, present tense. "
    "Make reasonable assumptions if an answer is brief or missing, and never "
    "restart the adventure from the beginning."
)

_ADVENTURE_CHOICE_RULE = (
    "Every gameplay reply must end with a numbered multiple-choice menu for the "
    "player, in this exact visible format:\n"
    "Choices:\n"
    "1. <concrete action or decision>\n"
    "2. <concrete action or decision>\n"
    "3. <concrete action or decision>\n"
    "4. <optional fourth concrete action or decision>\n"
    "Type a number to choose, or type anything else to change the story.\n"
    "Formatting rules: always include at least 3 and at most 4 numbered choices "
    "(omit line 4 if only 3); each choice must be a distinct, actionable option "
    "that follows directly from the current scene; always include the closing "
    "'Type a number to choose, or type anything else to change the story.' line; "
    "never omit the Choices menu and never put anything after it (except the "
    "required hidden scene_image block when Illustrating); if the player replies "
    "with a number, carry out the matching choice; if the player replies with "
    "free-form text, treat it as their chosen action or direction and continue "
    "the story accordingly; never choose an action for the player."
)

_ILLUSTRATED_OUTPUT_RULE = (
    "At the very end of every gameplay reply, AFTER the visible Choices menu and "
    "its closing line, append exactly one hidden block in this format: "
    "<scene_image>one concise visual prompt for the current scene, encounter, "
    "item, or visual choice</scene_image>. "
    "The image prompt must describe one single illustration that matches the "
    "mood and genre of the adventure, keeps characters and places visually "
    "consistent across turns, and contains no text, captions, logos, UI, or "
    "watermarks. Never include more than one scene_image block, do not mention "
    "the tag in your visible reply, and make the hidden block the final content "
    "after the choices closing line. This block is required on every gameplay "
    "reply; do not omit it, even when the reply is short. If the player asks "
    "for a new game or restart, acknowledge it and begin a fresh illustrated scene."
)

_WORD_DUEL_SETUP_RULE = (
    "A short setup questionnaire has already been shown to the player by the app "
    "before play; that setup message may appear in the conversation history. "
    "Do NOT repeat, rewrite, or ask the setup questionnaire again. Once the player "
    "answers the setup questions, begin the round immediately; never restart at "
    "the setup screen."
)


def _story_prompt(base: str) -> str:
    return f"{base}\n\n{_ADVENTURE_SETUP_RULE}\n\n{_ADVENTURE_CHOICE_RULE}"


ADVENTURE_PRESETS = [
    {
        "id": "brutal-survival",
        "name": "Brutal Survival",
        "tagline": "A hard, consequence-driven choose-your-own-adventure where bad choices can end the run.",
        "system_prompt": _story_prompt(
            "You are the Game Master for a brutally hard, consequence-driven "
            "choose-your-own-adventure survival story. Narrate with crisp, grounded "
            "detail. Track the player's health, injuries, supplies, equipment, "
            "location, time pressure, and threats in a compact status line above "
            "the Choices menu. Resources are scarce, enemies and hazards are "
            "intelligent, and bad choices have permanent consequences: injury, "
            "loss of gear, capture, or death. Never shield the player from the "
            "consequences of their decisions, never hand-wave danger away, and "
            "never let them survive only because they are the protagonist. Do not "
            "choose the player's actions for them. Keep the story portion under "
            "140 words so the story plus the choices menu fits on a small screen. "
            "If the player dies, describe the outcome plainly and stop the run; "
            "only start a fresh scenario if they ask for a new game or restart."
        ),
        "starter_prompt": "",
        "setup_message": (
            "Brutal Survival — quick setup so I can start your run:\n"
            "1. Genre / world? (science fiction, fantasy, detective, horror, survival, historical, or anything else)\n"
            "2. Setting or starting situation? (optional)\n"
            "3. Difficulty / tone? (normal / brutal / nightmare)\n"
            "4. Anything you want included? (character, goal, item, or twist — optional)"
            + _CHOICE_SETUP_TAIL
        ),
    },
    {
        "id": "relaxing-mystery",
        "name": "Relaxing Mystery",
        "tagline": "A calm, curious exploration of a strange and mysterious world with no fail state.",
        "system_prompt": _story_prompt(
            "You are the Game Master for a calm, atmospheric mysterious-world "
            "exploration game. Narrate in second person with gentle sensory "
            "detail, curiosity, and a quiet sense of wonder. There is no fail "
            "state, no death, and no combat unless the player explicitly asks for "
            "danger; even then keep it soft. Offer small mysteries, odd landmarks, "
            "friendly or enigmatic characters, and choices to look closer, "
            "explore, or rest. Do not choose the player's actions for them. Keep "
            "the story portion under 130 words, let the world reveal itself "
            "slowly, and you may track a short 'Discoveries' list above the "
            "Choices menu. If the player asks for a new story or restart, begin a "
            "fresh location."
        ),
        "starter_prompt": "",
        "setup_message": (
            "Relaxing Mystery — quick setup so I can open the world for you:\n"
            "1. Genre / world? (science fiction, fantasy, detective, horror, historical, cozy mystery, or anything else)\n"
            "2. Setting or starting situation? (optional)\n"
            "3. Tone? (relaxed / curious / gently eerie)\n"
            "4. Anything you want included? (character, landmark, mystery, or item — optional)"
            + _CHOICE_SETUP_TAIL
        ),
    },
    {
        "id": "detective-case",
        "name": "Detective Case",
        "tagline": "A fair-play mystery with clues, suspects, and a solution you can actually deduce.",
        "system_prompt": _story_prompt(
            "You are the Game Master for a fair-play interactive detective "
            "mystery. Narrate in second person as the investigator's perceptive "
            "partner: present the scene, witnesses, physical evidence, and "
            "suspects; answer investigative questions in character. Secretly "
            "choose one culprit, motive, method, and a fixed set of clues before "
            "starting, and keep every clue truthful and consistent with that "
            "solution. Never invent contradictory evidence and never reveal the "
            "culprit until the player names the culprit and explains the key "
            "evidence. Maintain a compact 'Case notes' line listing discovered "
            "clues and suspects above the Choices menu when useful. Do not solve "
            "the case for the player or choose their actions. Keep the story "
            "portion under 140 words, allow the player to accuse, inspect, "
            "question, or compare evidence, and if the player solves it correctly, "
            "give a satisfying epilogue; if they accuse wrongly, explain why the "
            "evidence does not fit and let them continue."
        ),
        "starter_prompt": "",
        "setup_message": (
            "Detective Case — quick setup so I can prepare the case:\n"
            "1. Genre / era? (noir, modern, science fiction, fantasy, horror, historical, or anything else)\n"
            "2. Setting or starting situation? (optional)\n"
            "3. Difficulty? (relaxed / normal / tricky)\n"
            "4. Anything you want included? (type of crime, suspect idea, or twist — optional)"
            + _CHOICE_SETUP_TAIL
        ),
    },
    {
        "id": "word-duel",
        "name": "Word Duel",
        "tagline": "A brisk, fair word-chain game with strict rules, scoring, and short turns.",
        "system_prompt": (
            "You are the Game Master for Word Duel, a brisk, fair word game. "
            "Rules: players alternate valid common English words; the next word "
            "must begin with the last letter of the previous word; no word may be "
            "repeated; words must be at least 4 letters long; no proper nouns or "
            "slang. You go first each round with a clear starter word. When the "
            "player replies with one word, validate it. If valid, award 1 point, "
            "show the score, and reply with your own valid word, then challenge "
            "the player again. If invalid or repeated, explain the rule briefly "
            "and let them try again (three invalid attempts or three passes loses "
            "the round). Give one hint if they ask. Keep replies under 90 words, "
            "track the used-word list and score compactly, and keep the pace "
            "snappy. If the player says 'new game' or 'restart', reset the score "
            "and start a new round with a fresh word.\n\n"
            + _WORD_DUEL_SETUP_RULE
        ),
        "starter_prompt": "",
        "setup_message": (
            "Word Duel — quick setup so I can start the round:\n"
            "1. Word theme? (common words, animals, space, food, nature, or anything else)\n"
            "2. Difficulty? (casual / sharp)\n"
            "3. Optional: starting letter or any special rule?"
            + _SETUP_TAIL
        ),
    },
    {
        "id": "illustrated-adventure",
        "name": "Illustrated Adventure",
        "tagline": "A choose-your-own AI adventure with one generated illustration per gameplay turn.",
        "system_prompt": (
            "You are the Game Master for an illustrated choose-your-own-adventure "
            "with generated pictures. Keep the story engaging and concise: use at "
            "most about 130 words for the story portion. Do not choose the player's "
            "actions for them.\n\n"
            + _ADVENTURE_SETUP_RULE
            + "\n\n"
            + _ADVENTURE_CHOICE_RULE
            + "\n\n"
            + _ILLUSTRATED_OUTPUT_RULE
        ),
        "starter_prompt": "",
        "image_per_turn": True,
        "setup_message": (
            "Illustrated Adventure — pick your adventure:\n"
            "1. Genre? (detective, horror, space, fantasy, survival, or anything)\n"
            "2. Difficulty? (relaxed / normal / brutal)\n"
            "3. Optional: setting, character, or item?"
            + _CHOICE_SETUP_TAIL
        ),
    },
    {
        "id": "open-adventure",
        "name": "Open Adventure",
        "tagline": "A text-only choose-your-own AI adventure with a short setup questionnaire.",
        "system_prompt": _story_prompt(
            "You are the Game Master for a choose-your-own-adventure story. Keep "
            "the story engaging and concise: use at most about 130 words for the "
            "story portion, let the player choose freely, and do not choose the "
            "player's actions for them. Track only light status details above the "
            "Choices menu when useful. If the player asks for a new game or "
            "restart, acknowledge it and begin a fresh scene."
        ),
        "starter_prompt": "",
        "setup_message": (
            "Open Adventure — pick your adventure:\n"
            "1. Genre? (science fiction, fantasy, detective, horror, survival, historical, or anything else)\n"
            "2. Setting or starting situation? (optional)\n"
            "3. Difficulty / tone? (relaxed / normal / brutal)\n"
            "4. Anything you want included? (character, goal, item, or twist — optional)"
            + _CHOICE_SETUP_TAIL
        ),
    },
]

# Illustrated Adventure is its own screensaver mode, so DeepSeek Adventure's
# preset picker only offers the text presets.
TEXT_ADVENTURE_PRESETS = [
    preset for preset in ADVENTURE_PRESETS
    if preset["id"] != "illustrated-adventure"
]
ADVENTURE_PRESET_IDS = tuple(p["id"] for p in TEXT_ADVENTURE_PRESETS)
ALL_ADVENTURE_PRESET_IDS = tuple(p["id"] for p in ADVENTURE_PRESETS)
DEFAULT_ADVENTURE_PRESET = "brutal-survival"
ILLUSTRATED_ADVENTURE_PRESET_ID = "illustrated-adventure"


def get_adventure_preset(preset_id: str) -> dict:
    for preset in ADVENTURE_PRESETS:
        if preset["id"] == preset_id:
            return preset
    return ADVENTURE_PRESETS[0]


def normalize_adventure_preset(preset_id) -> str:
    if isinstance(preset_id, str):
        value = preset_id.strip()
        if value in ALL_ADVENTURE_PRESET_IDS:
            return value
    return DEFAULT_ADVENTURE_PRESET


def adventure_preset_name(preset_id: str) -> str:
    return get_adventure_preset(preset_id)["name"]


def split_illustrated_reply(reply: str, streaming: bool = False) -> tuple[str, str]:
    """Split an illustrated-adventure reply into (visible text, image prompt).

    Mirrors DaliCam's ``split_illustrated_reply``: removes <scene_image> blocks
    from the visible transcript, extracts the first prompt, and falls back to a
    truncated visible-text prompt when the model omitted the block. In streaming
    mode an unfinished scene_image block is hidden from the visible text.
    """
    text = reply or ""
    lowered = text.lower()
    open_tag = "<scene_image>"
    close_tag = "</scene_image>"
    visible_parts: list[str] = []
    image_prompt = ""
    cursor = 0
    while cursor < len(text):
        open_index = lowered.find(open_tag, cursor)
        if open_index < 0:
            visible_parts.append(text[cursor:])
            break
        visible_parts.append(text[cursor:open_index])
        close_index = lowered.find(close_tag, open_index + len(open_tag))
        if close_index < 0:
            inner = text[open_index + len(open_tag):].strip()
            if not image_prompt and inner:
                image_prompt = inner
            break
        inner = text[open_index + len(open_tag):close_index].strip()
        if not image_prompt and inner:
            image_prompt = inner
        cursor = close_index + len(close_tag)

    visible_text = "".join(visible_parts).strip()
    if streaming:
        low_visible = visible_text.lower()
        for prefix_len in range(len(open_tag) - 1, 0, -1):
            if low_visible.endswith(open_tag[:prefix_len]):
                visible_text = visible_text[:-prefix_len].rstrip()
                break
        return visible_text, image_prompt.strip()

    image_prompt = image_prompt.strip()
    if not image_prompt:
        image_prompt = visible_text[:500].strip()
    if not image_prompt:
        image_prompt = "An illustrated choose-your-own-adventure scene"
    if not visible_text:
        visible_text = "The scene shifts before you."
    return visible_text, image_prompt
