"""Sharper full-screen pages, with the layout of the plain ones."""

import asyncio
from dataclasses import replace
from io import BytesIO
import unittest

from PIL import Image, ImageChops

from support import Alert, graph, live, pages, playing, render, sharpness, sheet

LOOK = render.make_look()
SHARP = replace(LOOK, sharp=sharpness.SHARP)
WASH = graph.Graph(
    "Power", "W", ((0, 5), (10, 2100), (78, 2)), 0, 80, "3:00", "4:20", "Peak {value}"
)


def photo(width, height):
    out = BytesIO()
    Image.linear_gradient("L").resize((width, height)).convert("RGB").save(out, "JPEG")
    return out.getvalue()


def opened(data):
    return Image.open(BytesIO(data)).convert("RGB")


class SharpTest(unittest.TestCase):
    def cases(self):
        rows = "Battery: 80%\nRange: 248 mi\nCost: $4.10"
        words = Alert("Ready", "Car", "mdi:car", details=rows, time="7:30")
        yield "ring", [words], {}
        yield "bars", [replace(words, details="Hall: 8%\nDoor: 14%")], {}
        yield "text", [replace(words, details="Many words to read. " * 30)], {}
        yield "columns", [replace(words, details="\n".join(f"V{n}: {n}" for n in range(14)))], {}
        yield "graph", [replace(words, graph="sensor.a")], {"graph": WASH}
        yield "camera", [replace(words, picture="k")], {"picture": photo(1600, 900)}
        yield "tall camera", [replace(words, picture="k")], {"picture": photo(900, 1600)}
        yield "wide art", [Alert("Home", "Sam", art="a")], {"art": {"a": photo(900, 300)}}
        yield "art", [Alert("Home", "Sam", art="a")], {"art": {"a": photo(700, 900)}}
        yield "list", [Alert("Ready", "Car", "mdi:car", time="7:30")] * 3, {}
        yield "held", [Alert("x", others=tuple([Alert("Ready", "Car")] * 12))], {}

    def test_same_layout_with_more_pixels(self):
        for name, alerts, more in self.cases():
            with self.subTest(name):
                small, _, plain = pages.draw(alerts, LOOK, "opened", **more)
                same, _, page = pages.draw(alerts, SHARP, "opened", **more)
                self.assertEqual(small, same)  # The notification itself does not change.
                plain, page = opened(plain), opened(page)
                self.assertEqual(page.width, 1920)
                self.assertEqual(page.height % 2, 0)
                self.assertLess(abs(page.height - plain.height * 1.5), 2)
                little = (160, plain.height // 8)
                apart = ImageChops.difference(
                    plain.resize(little, Image.Resampling.BOX),
                    page.resize(little, Image.Resampling.BOX),
                )
                self.assertLess(max(high for _, high in apart.getextrema()), 80)

    def test_a_song(self):
        song = playing.Song("A song", "Artist", "Album", "Hall", 222)
        page, top = playing.draw_song(song, None, SHARP)
        self.assertEqual(page.image.size, (1920, 1080))
        before = page.image.tobytes()
        playing.draw_bar(page.copy(), top, 80, 222, SHARP)
        self.assertEqual(page.image.tobytes(), before)

    def test_a_live_page_keeps_its_shape(self):
        for height in (720, 742, 880, 1070):
            for look in (LOOK, SHARP):
                page = sheet.Sheet(look, height).image
                follow = Follow(None, look, None, None)
                with self.subTest(height=height, sharp=look.sharp):
                    asyncio.run(follow.async_page(render.jpeg(page)))
                    self.assertEqual(follow._height, height)

    def test_gives_up_only_on_a_slow_computer(self):
        sharp = sharpness.Sharpness()
        for seconds in (0.1, 2, 2, 0.1, 2, 2):
            sharp.took(seconds)
        self.assertEqual(sharp.now, 1.5)
        sharp.took(2)
        self.assertEqual(sharp.now, 1)


class Follow(live.Live):
    async def _async_draw(self):
        return None


if __name__ == "__main__":
    unittest.main()
