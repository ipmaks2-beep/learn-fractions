"""Tests for the TASK12 exercise settings: registry and JSON config."""

import os
import sys
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json

import core.registry
from core.registry import build, build_all, catalog_keys
from exercises.number_line_exercise import NumberLineExercise
from core.exercise_config import load, save
from core.settings_ui import Settings, _enabled, _new_state, _toggle


class TestRegistry(unittest.TestCase):
    def test_build_all_returns_constructible_exercises_without_crashing(self):
        # Broken catalog entries are skipped (see skip test below), so the
        # result may be smaller than the catalog — but never raises.
        exercises = build_all()
        self.assertLessEqual(len(exercises), len(catalog_keys()))
        self.assertGreater(len(exercises), 0)
        for ex in exercises:
            self.assertIsInstance(ex.get_type(), str)

    def test_build_returns_only_enabled(self):
        exercises = build({"russian_missing_letter"})
        self.assertEqual([ex.get_type() for ex in exercises],
                         ["russian_missing_letter"])

    def test_build_empty_set_returns_empty_list(self):
        self.assertEqual(build(set()), [])

    def test_catalog_keys_are_unique(self):
        keys = catalog_keys()
        self.assertEqual(len(keys), len(set(keys)))

    def test_build_skips_exercises_that_fail_to_construct(self):
        # A broken catalog entry (e.g. bad data file) must not crash the
        # whole game; it is skipped with a warning.
        def broken():
            raise ValueError("bad data file")

        saved = core.registry._catalog
        core.registry._catalog = lambda: [("ok", lambda: NumberLineExercise()),
                                     ("broken", broken)]
        try:
            exercises = build_all()
        finally:
            core.registry._catalog = saved
        self.assertEqual(len(exercises), 1)
        self.assertEqual(exercises[0].get_type(), "number_line")


class TestConfigFile(unittest.TestCase):
    def test_missing_file_all_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            self.assertEqual(load(path), set(catalog_keys()))

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            save({"russian_missing_letter", "number_line"}, path)
            self.assertEqual(load(path), {"russian_missing_letter", "number_line"})

    def test_unknown_id_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            save({"number_line"}, path)
            with open(path) as f:
                data = json.load(f)
            data["enabled"].append("some_future_exercise")
            with open(path, "w") as f:
                json.dump(data, f)
            self.assertEqual(load(path), {"number_line"})

    def test_invalid_json_all_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            with open(path, "w") as f:
                f.write("{not valid json")
            self.assertEqual(load(path), set(catalog_keys()))

    def test_saved_file_is_sorted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            save({"russian_sentence_words", "number_line"}, path)
            with open(path) as f:
                data = json.load(f)
            self.assertEqual(data["enabled"], ["number_line", "russian_sentence_words"])


class TestSettingsStateLogic(unittest.TestCase):
    """Internal pure functions behind the Settings interface."""

    def test_new_state_defaults_all_enabled(self):
        state = _new_state(catalog_keys(), None)
        self.assertTrue(all(state.values()))

    def test_new_state_off_for_keys_absent_from_saved_config(self):
        # A saved config records its full enabled set, so a key missing
        # from it means the user turned it off.
        state = _new_state(["a", "b"], {"a"})
        self.assertFalse(state["b"])
        self.assertTrue(state["a"])

    def test_toggle_flips_row(self):
        state = _new_state(["a", "b", "c"], None)
        updated = _toggle(state, ["a", "b", "c"], row=1)
        self.assertFalse(updated["b"])
        self.assertTrue(updated["a"] and updated["c"])
        # Original state is not mutated
        self.assertTrue(state["b"])

    def test_toggle_out_of_range_is_noop(self):
        state = _new_state(["a", "b"], None)
        self.assertEqual(_toggle(state, ["a", "b"], row=5), state)

    def test_enabled_returns_only_ticked(self):
        state = _new_state(["a", "b", "c"], None)
        state = _toggle(state, ["a", "b", "c"], row=0)
        state = _toggle(state, ["a", "b", "c"], row=2)
        self.assertEqual(_enabled(state), {"b"})


class TestSettingsModule(unittest.TestCase):
    """The Settings module's interface: open/handle/render/close."""

    def setUp(self):
        import pygame
        pygame.init()
        self.screen = pygame.display.set_mode((800, 600))
        self.fonts = {'main': pygame.font.Font(None, 36),
                      'small': pygame.font.Font(None, 24)}
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.config_path = os.path.join(self._tmp.name, "config.json")

    def _settings(self, on_change=None):
        from core.settings_ui import Settings
        return Settings(on_change=on_change, config_path=self.config_path)

    def test_open_renders_without_crash(self):
        settings = self._settings()
        settings.open()
        settings.render(self.screen, self.fonts)  # must not raise

    def test_click_on_row_toggles_that_exercise(self):
        settings = self._settings()
        settings.open()
        row = settings._row_for_click(100, 100)
        self.assertIsNotNone(row)
        self.assertTrue(settings.handle(("click", 100, 100)))
        self.assertFalse(settings.state[settings.keys[row]])
        settings.render(self.screen, self.fonts)  # must not raise

    def test_done_saves_config_and_closes(self):
        settings = self._settings()
        settings.open()
        rect = settings._row_rect(0)  # toggle one row so state differs from all-on
        settings.handle(("click", rect.centerx, rect.centery))
        settings.handle(("click", 695, 40))  # Done button center
        self.assertFalse(settings.is_open)
        self.assertEqual(load(self.config_path), settings.enabled_keys())

    def test_close_invokes_on_change_with_enabled_keys(self):
        seen = []
        settings = self._settings(on_change=seen.append)
        settings.open()
        settings.handle(("confirm",))
        self.assertEqual(seen, [settings.enabled_keys()])

    def test_real_pygame_click_toggles_row(self):
        # The game loop passes pygame events, not tuples: clicks must work
        # through GameManager.handle_input -> translate() as well.
        import pygame
        from core.game_manager import GameManager
        gm = GameManager([], self.screen, self.fonts)
        gm.config_path = self.config_path
        gm.open_settings()
        keys = gm.settings.keys
        row_rect = gm.settings._row_rect(3)
        ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                pos=(row_rect.centerx, row_rect.centery))
        gm.handle_input(ev)
        self.assertFalse(gm.settings.state[keys[3]])

    def test_closing_with_all_off_keeps_screen_open_and_saves_empty(self):
        settings = self._settings()
        settings.open()
        for i in range(len(settings.keys)):
            r = settings._row_rect(i)
            settings.handle(("click", r.centerx, r.centery))
        settings.handle(("click", 695, 40))  # Done
        self.assertTrue(settings.is_open)  # nothing to play: stays open
        self.assertEqual(load(self.config_path), set())

    def test_manager_rebuilds_exercise_list_on_close(self):
        # GameManager wires Settings.on_change to rebuild its exercise list.
        from core.game_manager import GameManager
        gm = GameManager([], self.screen, self.fonts)
        gm.config_path = self.config_path
        gm.open_settings()
        # Untick everything except russian_missing_letter, then Done
        for i, key in enumerate(gm.settings.keys):
            if key != "russian_missing_letter":
                r = gm.settings._row_rect(i)
                gm.handle_input(("click", r.centerx, r.centery))
        gm.handle_input(("click", 695, 40))  # Done
        self.assertEqual([ex.get_type() for ex in gm.exercises],
                         ["russian_missing_letter"])


if __name__ == "__main__":
    unittest.main()