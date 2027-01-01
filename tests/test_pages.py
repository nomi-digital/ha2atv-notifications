"""What shows when a notification is opened, and what stays in the small one."""

from dataclasses import replace
from io import BytesIO
import unittest
from unittest import mock

from PIL import Image

from support import Alert, pages, render, sheet, words

LOOK = render.Look(note="Message from Home Assistant.")
LIST = "Hall: 8%\nBathroom: 12%\nLiving room: 15%"


def size(data):
    with Image.open(BytesIO(data)) as image:
        return image.size


def photo(width, height):
    out = BytesIO()
    Image.new("RGB", (width, height), (40, 90, 160)).save(out, "JPEG")
    return out.getvalue()


class PagesTest(unittest.TestCase):
    """The full-screen page of an alert."""

    def test_every_notification_opens_on_a_page(self):
        for alerts in (
            [Alert("Done", "Laundry")],
            [Alert("One", "A", time="7:30"), Alert("Two " * 30), Alert("Three")],
            [Alert("word " * 40, "Backup")],
        ):
            for details in ("opened", "notification"):
                image, _, page = pages.draw(alerts, LOOK, details)
                self.assertEqual(size(image), size(page))
                self.assertGreaterEqual(size(image)[1], 720)  # It fills the screen.

    def test_the_button_line_fits_in_every_language(self):
        for language, its in words.WORDS.items():
            with self.subTest(language):
                self.assertEqual(its["more"].count(render.BUTTON), 1)
                parts = [part.strip() for part in its["more"].split(render.BUTTON)]
                parts = [part for part in parts if part]
                beside_the_note = render.WIDTH - 2 * render._MARGIN
                self.assertLess(render._more_width(parts, 64), beside_the_note)

    def test_only_more_to_see_is_mentioned(self):
        for alert, mentioned in (
            (Alert("Done", "Laundry"), False),
            (Alert("Done", "Laundry", details="X"), True),
            (Alert("word " * 200, "Backup"), True),
        ):
            with mock.patch.object(render, "_draw_more", wraps=render._draw_more) as more:
                pages.draw([alert], LOOK, "opened", None, "Press {button} for more")
            self.assertEqual(more.called, mentioned)

    def test_details_open_on_a_page_of_the_same_shape(self):
        for details in ("opened", "notification"):
            with self.subTest(details):
                alert = Alert("3 devices", "Batteries", details=LIST, time="7:30")
                image, count, page = pages.draw([alert, Alert("Other")], LOOK, details)
                self.assertEqual(count, 1)  # It shows by itself.
                self.assertEqual(size(image), size(page))
                self.assertGreaterEqual(size(image)[1], 720)

    def test_details_only_show_in_the_notification_when_asked(self):
        plain = pages.draw([Alert("3 devices", details="X")], LOOK, "opened")[0]
        other = pages.draw([Alert("3 devices", details="Y")], LOOK, "opened")[0]
        self.assertEqual(plain, other)
        inside = pages.draw([Alert("3 devices", details="X")], LOOK, "notification")[0]
        self.assertNotEqual(plain, inside)

    def test_off_ignores_details_and_pictures(self):
        alerts = [Alert("One", details=LIST), Alert("Two")]
        image, count, page = pages.draw(alerts, LOOK, "off", photo(640, 480))
        plain = [Alert("One"), Alert("Two")]
        self.assertEqual((image, count, page), pages.draw(plain, LOOK, "off"))
        self.assertEqual(count, 2)
        self.assertEqual(size(image), size(page))

    def test_a_message_that_is_cut_short_opens_in_full(self):
        long = Alert("Some words that go on. " * 30, "Backup")
        image, _, page = pages.draw([long], LOOK, "opened")
        self.assertEqual(size(image), size(page))
        self.assertGreater(size(image)[1], 720)

    def test_an_alert_with_more_to_see_waits_for_those_before_it(self):
        alerts = [Alert("One"), Alert("Two"), Alert("Three", details=LIST)]
        self.assertEqual(pages.draw(alerts, LOOK, "opened")[1], 2)

    def test_a_lost_camera_picture_leaves_the_words(self):
        alert = Alert("Someone", picture="gone")
        image, count, page = pages.draw([alert, Alert("Two")], LOOK, "opened", None)
        self.assertEqual(count, 2)
        self.assertIsNotNone(page)

    def test_camera_pictures_of_any_shape(self):
        for shape in ((640, 360), (640, 480), (480, 640), (2560, 1440), (3000, 500)):
            for details in ("opened", "notification"):
                with self.subTest(shape=shape, details=details):
                    alert = Alert("Person " * 40, "Yard " * 40, time="12:59", picture="x")
                    image, _, page = pages.draw([alert], LOOK, details, photo(*shape))
                    self.assertEqual(size(image), size(page))
                    self.assertGreaterEqual(size(image)[1], 720)

    def test_the_button_line_stays_out_of_the_dark_part(self):
        plain = render.Look()
        for message in ("Done", "word " * 14, "word " * 90):
            for language, its in words.WORDS.items():
                with self.subTest(message=message[:9], language=language):
                    alert = Alert(message, "Car", details=LIST)
                    image, _, _ = pages.draw([alert], plain, "opened", None, its["more"])
                    with Image.open(BytesIO(image)) as card:
                        low = card.crop((0, card.height - render._BADGE_TALL, card.width, card.height))
                        self.assertLess(max(high for _, high in low.getextrema()), 60)

    def test_space_above_the_name_of_the_camera(self):
        values = [f"Name {i}: {i} h" for i in range(12)]
        texts = ["", "word " * 30, "word " * 300, LIST, "Battery: 80%\n" + values[1]]
        texts += ["\n".join(values[:n]) for n in (2, 3, 5, 6, 9, 12)]
        texts += ["Battery: 80%\n" + "\n".join(values[:n]) for n in (2, 3, 4, 6, 7)]
        several = [Alert("word " * n, "A", time="7:30") for n in (1, 9, 40)]
        cases = [[Alert("word " * n, "A", details=text)] for text in texts for n in (1, 30)]
        for alerts in [*cases, several[:2], several, [*several, Alert("One")]]:
            with self.subTest(alerts=str(alerts)[:80]):
                if len(alerts) > 1:
                    page = pages._list_page(alerts, LOOK)
                else:
                    page = pages._page(alerts[0], LOOK, None)
                page = page.image
                below = page.crop((0, pages._BOTTOM + 4, page.width, page.height))
                self.assertEqual(len(below.getcolors()), 1)

    def test_space_between_alerts_in_a_list(self):
        """Look for words close to the lines, which start under the words."""
        for count in (2, 3, 4):
            with self.subTest(count):
                page = pages._list_page([Alert("Ready", "Car", time="7:30")] * count, LOOK).image
                row = (pages._BOTTOM - pages._TOP) / count
                for index in range(1, count):
                    line = round(pages._TOP + index * row)
                    for top in (line - 14, line + 3):
                        strip = page.crop((0, top, page.width, top + 11))
                        self.assertEqual(len(strip.getcolors()), 1)

    def test_what_counts_as_a_list(self):
        self.assertEqual(pages.as_list("Hall: 8%\n- Bath: 9%"), [("Hall", "8%"), ("Bath", "9%")])
        self.assertEqual(pages.as_list("Couloir : 8 %\nBain : 9 %")[0], ("Couloir", "8 %"))
        for text in ("", "Hall: 8%", "Hall: 8%\nand more", f"Hall: {'x' * 40}\nBath: 9%"):
            self.assertIsNone(pages.as_list(text))

    def test_odd_and_very_long_words_can_be_drawn(self):
        for text in ("", "😀", "x" * 5000, "a: b\n" * 200, f"{'n' * 300}: 5\nb: 6"):
            for title in (None, "", "T" * 300):
                with self.subTest(text=text[:9], title=title and title[:3]):
                    pages.draw([Alert("m", title, details=text or None)], LOOK, "opened")

    def test_every_language_shows_its_sample_as_a_list(self):
        for language, its in words.WORDS.items():
            with self.subTest(language):
                self.assertEqual(len(pages.as_list(its["batteries_list"])), 4)


    def test_a_tall_notification_without_details_opens_whole(self):
        alert = Alert("The freezer door is open and warm. " * 5, "Freezer", details="a: 1\nb: 2")
        card, _, page = pages.draw([alert], LOOK, "off")
        self.assertEqual(size(card), size(page))
        card, _, page = pages.draw([Alert("Hi")], LOOK, "off")
        self.assertEqual(size(card), size(page))

    def drawn(self, details, message=""):
        words = []
        real = pages._draw_lines

        def keep(draw, lines, *rest):
            words.extend(lines)
            real(draw, lines, *rest)

        pages._draw_lines = keep
        try:
            pages._page(Alert(message, "Sensors", details=details), LOOK, None)
        finally:
            pages._draw_lines = real
        return words

    def test_a_long_list_keeps_its_names(self):
        rows = [f"Sensor {n}: 2026-12-30 14:22:10 UTC" for n in range(8)]
        self.assertIn("Sensor 5", self.drawn("\n".join(rows)))
        rows = [f"Sensor {n}: closed" for n in range(17)]
        words = self.drawn("\n".join(rows))
        self.assertIn("Sensor 14", words)
        self.assertIn("+2", words)

    def test_a_long_text_tells_that_it_goes_on(self):
        self.assertTrue(self.drawn("il.i,l;i " * 300)[-1].endswith("…"))

    def test_only_a_short_message_goes_under_the_title(self):
        tiles, real = [], sheet.Sheet.icon
        sheet.Sheet.icon = lambda *a: tiles.append(a[4])
        try:
            for message in ("Done", "", "A long message that goes on " * 4):
                self.drawn("a: on\nb: off", message)
        finally:
            sheet.Sheet.icon = real
        self.assertEqual(tiles, [pages._TALL_TILE, pages._TILE, pages._TILE])


class ArtTest(unittest.TestCase):
    """Check pictures that show in place of an icon."""

    def _draw(self, alert, art, **more):
        with mock.patch.object(pages, "jpeg", side_effect=lambda image: image):
            return pages.draw([alert], LOOK, "opened", art=art, **more)

    def test_shows_in_both_places(self):
        _, _, page = self._draw(Alert("Home", "Sam", art="a"), {"a": photo(800, 800)})
        blue = page.getpixel((288, 292))
        self.assertLess(max(abs(x - y) for x, y in zip(blue, (40, 90, 160))), 6)

    def test_is_large_in_the_notification_unless_the_words_need_the_room(self):
        for text, large in (("Nova Coast\nHarbor", True), ("Many words. " * 30, False)):
            for look in (LOOK, render.make_look(text_size="large", note="A note")):
                with self.subTest(text=text[:9], note=look.note):
                    pictures = {"a": Image.new("RGB", (9, 9), "red")}
                    look = replace(look, pictures=pictures)
                    image, *_ = render._draw_one(Alert(text, "Sam", art="a"), look, 0)
                    red = image.getcolors(1 << 24)
                    red = sum(count for count, color in red if color == (255, 0, 0))
                    self.assertEqual(red > 300 * 300, large)

    def test_stays_above_the_words_of_apple_tv(self):
        for shape in ((800, 800), (400, 800), (1600, 1000), (3000, 500)):
            for text in ("Home", "A message that goes on for a while. " * 5):
                with self.subTest(shape=shape, text=text[:9]):
                    alert = Alert(text, "Sam", time="5:12", art="a", details=LIST)
                    _, _, page = self._draw(alert, {"a": photo(*shape)})
                    low = page.crop((0, page.height - 720 + 560, 1280, page.height))
                    self.assertEqual(len(low.getcolors()), 1)

    def test_long_details_get_the_whole_page(self):
        look = render.Look(pictures={"a": Image.new("RGB", (9, 9))})
        alert = Alert("Home", "Sam", art="a", details="Many words to read. " * 60)
        self.assertIsNone(pages._art_page(alert, look, look.pictures["a"]))

    def test_an_unreadable_picture_leaves_the_icon(self):
        alert = Alert("Home", "Sam", art="a")
        image, count, page = self._draw(alert, {"a": b"no picture"})
        self.assertEqual(count, 1)
        self.assertIsNotNone(page)

if __name__ == "__main__":
    unittest.main()
