"""The ready-made automations, and the copies of them that can be shared."""

import json
from pathlib import Path
import re
import unittest

from support import PACKAGE, ready_made, words

SHARED = Path(PACKAGE).parents[1] / "blueprints"


class ReadyMadeTest(unittest.TestCase):
    def test_every_language_has_every_word(self):
        found = json.loads((Path(PACKAGE) / "ready_made" / "words.json").read_text())
        self.assertEqual(set(found), set(words.WORDS))
        for its in found.values():
            self.assertEqual(set(its), set(found["en"]))
            self.assertFalse([text for key, text in its.items() if '"' in text or "'" in text and key != "money"])

    def test_every_word_has_its_place(self):
        for language in words.WORDS:
            for name in ready_made.NAMES:
                text = ready_made.ready_made(name, language)
                self.assertIsNone(re.search(r"\[\[[a-z_]+\]\]|#include", text))
                self.assertIn("name: ", text)

    def test_the_shared_copies_are_up_to_date(self):
        for name in ready_made.NAMES:
            self.assertEqual((SHARED / f"{name}.yaml").read_text(), ready_made.ready_made(name))
