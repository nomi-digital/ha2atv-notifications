"""Finds and draws the emoji that a title starts with."""

import unittest

from support import Alert, emoji, repeats


class SplitTest(unittest.TestCase):
    """Check what counts as an emoji at the start."""

    def test_takes_the_first_emoji(self):
        for text, first, rest in (
            ("🎂 Sam's birthday", "🎂", "Sam's birthday"),
            ("🗑️Trash", "🗑️", "Trash"),
            ("✈ Flight", "✈", "Flight"),
            ("👩🏽‍🚒 Fire drill", "👩🏽‍🚒", "Fire drill"),
            ("🇳🇱 Netherlands", "🇳🇱", "Netherlands"),
            ("1️⃣ First", "1️⃣", "First"),
            ("🎂🎉 Party", "🎂", "🎉 Party"),
            ("🎂", "🎂", ""),
        ):
            with self.subTest(text=text):
                self.assertEqual(emoji.split_emoji(text), (first, rest))

    def test_leaves_plain_text_alone(self):
        for text in ("Laundry", "5 minutes left", "#1", "→ Next", "© 2027", "-5 °C", ""):
            with self.subTest(text=text):
                self.assertEqual(emoji.split_emoji(text), (None, text))


class DrawTest(unittest.TestCase):
    """Check that the fonts give a picture of the right size."""

    def test_every_kind_has_a_picture(self):
        england = "🏴\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f"
        for one in ("🎂", "✈", "❤️", "👩🏽‍🚒", "1️⃣", "👨‍👩‍👧‍👦", "🇳🇱", england):
            with self.subTest(emoji=one):
                picture = emoji.emoji_picture(one, 100)
                self.assertEqual(max(picture.size), 100)
                self.assertGreater(picture.getchannel("A").getextrema()[1], 200)

    def test_an_unknown_one_has_none(self):
        self.assertIsNone(emoji.emoji_picture("\U0001faff", 100))

    def test_an_unknown_group_shows_its_first(self):
        self.assertIs(
            emoji.emoji_picture("🎂\u200d🚒", 100) is None, False
        )


class StopTest(unittest.TestCase):
    """Check that a repeating alert stops by its title, with or without the emoji."""

    def test_either_title_stops_it(self):
        for title in ("🧊 Freezer", "freezer"):
            with self.subTest(title=title):
                stopped = []
                held = repeats.Repeats(
                    lambda *_: lambda: None, lambda alert, _: stopped.append(alert)
                )
                alert = Alert("Open", "Freezer", "emoji:🧊", repeat=True)
                held.add(alert)
                held.stop_all("Garage")
                self.assertEqual(stopped, [])
                held.stop_all(title)
                self.assertEqual(stopped, [alert])
