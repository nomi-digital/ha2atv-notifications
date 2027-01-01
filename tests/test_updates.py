"""Updates of the ready-made automations."""

from pathlib import Path
import json
import unittest

from support import ready_made

from homeassistant.util.yaml import parse_yaml

LANGUAGES = ("en", "de", "es", "fr", "nl")


class UpdateTest(unittest.TestCase):
    def test_new_ones_are_up_to_date_in_their_language(self):
        for name in ready_made.NAMES:
            for language in LANGUAGES:
                with self.subTest(name=name, language=language):
                    saved = parse_yaml(ready_made.ready_made(name, language))
                    self.assertFalse(ready_made.outdated(name, saved))
                    title = saved["blueprint"]["name"]
                    self.assertEqual(ready_made.language_of(name, title), language)

    def test_those_from_before_are_outdated(self):
        for saved in ({}, {"variables": None}, {"variables": {"battery": "x"}}):
            self.assertTrue(ready_made.outdated("car_charged", saved))
            self.assertFalse(ready_made.outdated("reminder", saved))

    def test_a_new_name_has_no_language(self):
        self.assertIsNone(ready_made.language_of("car_charged", "My car"))

    def test_each_update_says_what_is_new(self):
        folder = Path(ready_made.__file__).parent / "translations"
        for language in LANGUAGES:
            words = json.loads((folder / f"{language}.json").read_text("utf-8"))
            for name in ready_made._NEWEST:
                self.assertTrue(words["config_panel"][f"{name}_new"])
