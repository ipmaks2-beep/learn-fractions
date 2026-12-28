"""Settings screen (TASK12): exercise enable/disable, deep behind one module.

The Settings module owns everything about the settings screen: toggle state,
row geometry, labels, saving, and rendering. Its interface is small:

    settings = Settings(on_change)          # on_change(enabled_keys) callback
    settings.open()                         # load saved config, show screen
    settings.handle(event) -> bool          # Normalized Event; True if consumed
    settings.render(screen, fonts)
    settings.is_open / settings.enabled_keys()

The pygame-free state logic (pure functions over dicts) lives in this module
as internal seams; nothing outside Settings needs to know about it.
"""

import os
from typing import Callable, Dict, List, Optional, Set

import pygame

from core import exercise_config
from core.registry import catalog_keys

# Short English UI labels per config key (exercise content stays Russian).
_LABELS: Dict[str, str] = {
    "number_line": "Number line",
    "fraction_comparison": "Compare fractions",
    "adv_comparison_easy": "Advanced comparison (easy)",
    "adv_comparison_medium": "Advanced comparison (medium)",
    "adv_comparison_hard": "Advanced comparison (hard)",
    "multiplication_easy": "Multiplication (easy)",
    "multiplication_medium": "Multiplication (medium)",
    "multiplication_hard": "Multiplication (hard)",
    "mult_times_table_4": "Times table up to 4",
    "mult_times_table_5": "Times table up to 5",
    "mult_times_table_6": "Times table up to 6",
    "mult_times_table_7": "Times table up to 7",
    "double_number_line_easy": "Two number lines (easy)",
    "double_number_line_medium": "Two number lines (medium)",
    "double_number_line_hard": "Two number lines (hard)",
    "russian_letter_listening": "Russian: listen and pick the letter",
    "russian_missing_letter": "Russian: missing letter",
    "russian_sentence_words": "Russian: which word is missing?",
}

# Layout constants (Rect internals; the interface never exposes them)
_ROW_X = 100
_ROW_WIDTH = 600
_ROW_HEIGHT = 28
_ROW_Y = 60
_DONE_RECT = pygame.Rect(620, 20, 150, 40)  # top-right


def _new_state(keys: List[str],
               saved_enabled: Optional[Set[str]]) -> Dict[str, bool]:
    """Build the initial toggle state.

    saved_enabled is None (no config file yet): everything on. A set: keys
    in it are on, others off.
    """
    if saved_enabled is None:
        return {key: True for key in keys}
    return {key: key in saved_enabled for key in keys}


def _toggle(state: Dict[str, bool], keys: List[str], row: int) -> Dict[str, bool]:
    """Return a new state with the row's exercise toggled."""
    if not 0 <= row < len(keys):
        return state
    updated = dict(state)
    key = keys[row]
    updated[key] = not updated[key]
    return updated


def _enabled(state: Dict[str, bool]) -> Set[str]:
    """The config keys currently ticked."""
    return {key for key, on in state.items() if on}


class Settings:
    """The exercise enable/disable screen, behind a small interface."""

    def __init__(self, on_change: Optional[Callable[[Set[str]], None]] = None,
                 config_path: Optional[str] = None):
        """
        Args:
            on_change: called with the enabled key set when the user closes
                       the screen with a non-empty selection. The caller
                       decides what to do (e.g. rebuild the exercise list).
            config_path: config file location; None uses the module default.
        """
        self._on_change = on_change
        self.config_path = config_path
        self.keys = catalog_keys()
        self.state: Dict[str, bool] = {key: True for key in self.keys}
        self.is_open = False

    # ---------- interface ----------

    def open(self) -> None:
        """Load the saved config and show the screen."""
        path = self.config_path or exercise_config.DEFAULT_CONFIG_PATH
        saved = exercise_config.load(path) if os.path.exists(path) else None
        self.state = _new_state(self.keys, saved)
        self.is_open = True

    def close(self) -> None:
        """Save the current toggles; close unless nothing is selected.

        An empty selection keeps the screen open: there would be nothing
        to play.
        """
        path = self.config_path or exercise_config.DEFAULT_CONFIG_PATH
        enabled = _enabled(self.state)
        exercise_config.save(enabled, path)
        if not enabled:
            return
        if self._on_change is not None:
            self._on_change(enabled)
        self.is_open = False

    def handle(self, event) -> bool:
        """
        Handle a Normalized Event while the screen is open.

        Args:
            event: ("click", x, y) or ("confirm",) tuple

        Returns:
            True if the event was consumed by the settings screen
        """
        if not self.is_open:
            return False
        if event[0] == "click":
            return self._click(event[1], event[2])
        if event[0] == "confirm":
            self.close()
            return True
        return False

    def render(self, screen, fonts: dict) -> None:
        """Render the settings screen onto the given surface."""
        main_font = fonts.get('main', fonts.get('font'))
        small_font = fonts.get('small', fonts.get('font'))

        screen.fill((255, 255, 255))

        if main_font:
            title = main_font.render("Settings: pick your exercises", True, (0, 0, 0))
            screen.blit(title, (_ROW_X, 20))

        for row, key in enumerate(self.keys):
            rect = self._row_rect(row)
            pygame.draw.rect(screen, (240, 240, 240), rect)
            pygame.draw.rect(screen, (200, 200, 200), rect, 1)
            tick = "[✓]" if self.state.get(key) else "[ ]"
            label = _LABELS.get(key, key)
            if small_font:
                text = small_font.render(f"{tick}  {label}", True, (0, 0, 0))
                screen.blit(text, (rect.x + 10, rect.y + 2))

        self._draw_button(screen, fonts, "Done", _DONE_RECT)

    def enabled_keys(self) -> Set[str]:
        """The config keys currently ticked."""
        return _enabled(self.state)

    # ---------- internal seams (private to the implementation) ----------

    def _row_rect(self, row: int) -> pygame.Rect:
        """The clickable rect of one settings row."""
        return pygame.Rect(_ROW_X, _ROW_Y + row * _ROW_HEIGHT,
                           _ROW_WIDTH, _ROW_HEIGHT)

    def _row_for_click(self, mouse_x: int, mouse_y: int) -> Optional[int]:
        """Return the row index at a click position, or None."""
        for row in range(len(self.keys)):
            if self._row_rect(row).collidepoint(mouse_x, mouse_y):
                return row
        return None

    def _click(self, mouse_x: int, mouse_y: int) -> bool:
        if _DONE_RECT.collidepoint(mouse_x, mouse_y):
            self.close()
            return True
        row = self._row_for_click(mouse_x, mouse_y)
        if row is not None:
            self.state = _toggle(self.state, self.keys, row)
            return True
        return False

    def _draw_button(self, screen, fonts: dict, text: str, rect: pygame.Rect) -> None:
        pygame.draw.rect(screen, (200, 200, 200), rect)
        pygame.draw.rect(screen, (0, 0, 0), rect, 2)
        font = fonts.get('main', fonts.get('font'))
        if font:
            text_surf = font.render(text, True, (0, 0, 0))
            screen.blit(text_surf, (rect.x + (rect.width - text_surf.get_width()) // 2,
                                    rect.y + (rect.height - text_surf.get_height()) // 2))
