"""Every language must have all the words, or gaps show up on screen."""

import json
from pathlib import Path
import re
import unittest

from support import PACKAGE, ready_made, words


def keys(tree, path=""):
    """Return every key in a translation file, with its path."""
    if not isinstance(tree, dict):
        return {path}
    return {found for key, value in tree.items() for found in keys(value, f"{path}/{key}")}


class WordsTest(unittest.TestCase):
    """The wording on the television and on the settings page."""

    def test_every_language_has_the_same_words(self):
        folder = Path(PACKAGE) / "translations"
        files = {file.stem: json.loads(file.read_text()) for file in folder.glob("*.json")}
        self.assertEqual(set(files), set(words.WORDS))
        for language, tree in files.items():
            with self.subTest(language):
                self.assertEqual(keys(tree), keys(files["en"]))
                self.assertEqual(set(words.WORDS[language]), set(words.WORDS["en"]))

    def test_the_settings_page_uses_only_words_that_exist(self):
        script = (Path(PACKAGE) / "frontend" / "settings.js").read_text()
        rows = script[script.index("const ROWS") : script.index("/* Each ready-made")]
        used = set(re.findall(r'"([a-z_0-9]+)"', rows)) | {"appearance", "notifications"}
        used |= set(re.findall(r'#(?:text|say)\("([a-z0-9_]+)"', script))
        used |= set(re.findall(r'#fail\(error, "([a-z_]+)"', script))
        used |= {"categories_note", "no_categories_note", "door_note_text"}
        used |= {"one_notification", "list", "opened", "sent", "waiting"}
        used |= {"pair", "not_paired", "connection", "paired"}
        used |= {"docker", "docker_note", "stuck", "stuck_note"}
        ready = script[script.index("const READY") : script.index("const BLUEPRINTS")]
        names = set(re.findall(r"^  ([a-z_]+): ", ready, re.MULTILINE))
        self.assertEqual(names, set(ready_made.NAMES))
        used |= names | {f"{name}_note" for name in names}
        used |= {f"{name}_new" for name in ready_made._NEWEST}
        used |= {"quiet_from", "quiet_until", "quiet_after", "quiet_after_note"}
        english = json.loads((Path(PACKAGE) / "translations" / "en.json").read_text())
        self.assertEqual(used, set(english["config_panel"]))


if __name__ == "__main__":
    unittest.main()
