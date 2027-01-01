"""Tests for values shown as a ring, as bars or as tiles."""

import unittest
from unittest import mock

from PIL import Image, ImageChops

from support import Alert, figures, pages, render

LOOK = render.make_look()
BOX = (64, 240, 1216, 572)


def shape(details, **extra):
    """Return what draws the details, and check that nothing leaves the box."""
    image = Image.new("RGB", (1280, 720), LOOK.background)
    alert = Alert("Message", details=details, **extra)
    drawn = []
    names = ("_draw_ring", "_draw_bars", "_draw_tiles", "_draw_first_large")
    real = {name: getattr(figures, name) for name in names}

    def watch(name):
        def run(*args):
            if done := real[name](*args):
                drawn.append(name.removeprefix("_draw_"))
            return done

        return run

    with mock.patch.multiple(figures, **{name: watch(name) for name in names}):
        figures.draw_figures(image, alert, pages.as_list(details), BOX, LOOK)
    background = Image.new("RGB", image.size, LOOK.background)
    if used := ImageChops.difference(image, background).getbbox():
        assert used[0] >= BOX[0] - 4 and used[2] <= BOX[2] + 4, used
        assert used[1] >= BOX[1] - 4 and used[3] <= BOX[3] + 4, used
    return drawn[0] if drawn else "list"


class FiguresTest(unittest.TestCase):
    def test_the_values_choose_the_shape(self):
        for details, expected in (
            ("Battery: 80%\nRange: 248 mi\nCost: $4.10", "ring"),
            ("Range: 248 mi\nBattery: 80 %", "ring"),
            ("Hall: 8%\nDoor: 14%", "bars"),
            ("Hall: 0%\nDoor: 100%\nYard: 12,5 %", "bars"),
            ("Range: 248 mi\nCost: $4.10", "tiles"),
            ("Disk: 40%\nMemory: 60%\nUptime: 3 days", "first_large"),
            ("Time: 1 h 20 min\nEnergy: 0.9 kWh\nCost: $0.11", "first_large"),
            ("\n".join(f"Value {i}: {i} W" for i in range(6)), "tiles"),
            ("\n".join(f"Value {i}: {i} W" for i in range(7)), "list"),
            ("\n".join(f"Value {i}: {i}%" for i in range(12)), "list"),
            ("A name that is much too long to be above a value: 5 W\nB: 2 W", "list"),
            ("A name that is much too long to be above a value: 5 W\nB: 2 W\nC: 3 W", "list"),
            ("Battery: 80%\n" + "\n".join(f"V{i}: {i} W" for i in range(6)), "ring"),
            ("Battery: 80%\n" + "\n".join(f"V{i}: {i} W" for i in range(7)), "list"),
            ("A name too long for a ring: 8%\nB: 2 W", "tiles"),
            ("Pool: Heating since this morning\nB: 2 W", None),
        ):
            with self.subTest(details):
                if expected:
                    self.assertEqual(shape(details), expected)
                else:
                    self.assertIsNone(pages.as_list(details))

    def test_units_are_smaller(self):
        for value, expected in (
            ("248 mi", ("248", "mi")),
            ("$4.10", ("$4.10", "")),
            ("5:10 AM", ("5:10", "AM")),
            ("4 h 50 min", ("4 h 50 min", "")),
            ("-5 °C", ("-5", "°C")),
            ("80%", ("80", "%")),
            ("3rd", ("3rd", "")),
            ("Open", ("Open", "")),
            ("2026-12-30", ("2026-12-30", "")),
            ("2 windows are open", ("2 windows are open", "")),
        ):
            self.assertEqual(figures.split_unit(value), expected)

    def test_percentages(self):
        for value, expected in (
            ("80%", 80),
            ("12,5 %", 12.5),
            ("0%", 0),
            ("120%", None),
            ("-5%", None),
            ("80", None),
            ("about 80%", None),
        ):
            self.assertEqual(figures.percentage(value), expected)

    def test_only_low_batteries_change_color(self):
        colors = render.TILE_COLORS
        low = Alert("", icon="mdi:battery-alert", color="purple")
        self.assertEqual(figures._color(low, [], "Hall", 8, LOOK), colors["red"])
        self.assertEqual(figures._color(low, [], "Hall", 15, LOOK), colors["orange"])
        self.assertEqual(figures._color(low, [], "Hall", 80, LOOK), colors["green"])
        named = [("Hall", "7%"), ("Outside temperature battery", "12%")]
        self.assertEqual(figures._color(low, named, "Hall", 7, LOOK), colors["red"])
        phone = [("Phone battery", "8%"), ("Humidity", "50%")]
        plain = Alert("", icon="mdi:phone", color="purple")
        self.assertEqual(
            figures._color(plain, phone, "Phone battery", 8, LOOK), colors["red"]
        )
        self.assertEqual(
            figures._color(plain, phone, "Humidity", 50, LOOK), colors["purple"]
        )
        mixed = [("Battery", "80%"), ("Humidity", "8%")]
        self.assertEqual(
            figures._color(low, mixed, "Humidity", 8, LOOK), colors["purple"]
        )
        other = Alert("", icon="mdi:water-percent", color="purple")
        self.assertEqual(figures._color(other, [], "Bath", 8, LOOK), colors["purple"])


    def test_numbers_keep_their_meaning(self):
        for text, same in (("－5%", "-5%"), ("10٫5%", "10.5%"), ("５０％", "50%")):
            self.assertEqual(render.clean(text), same)
        self.assertEqual(pages.as_list("-5 °C: 25%\n- Hall: 8%")[0], ("-5 °C", "25%"))
        for value, parts in (
            ("1 234 W", ("1 234", "W")),
            ("2 m/s2", ("2", "m/s2")),
            ("1 h 20 min", ("1 h 20 min", "")),
        ):
            self.assertEqual(figures.split_unit(value), parts)
        self.assertEqual(figures._rounded_off("33.333333%"), "33.3%")
        self.assertFalse(figures._of_battery("Accuracy"))

    def test_hundreds_of_percentages_can_be_drawn(self):
        page = pages.draw([Alert("Hi", details="A: 1%\n" * 300)], render.Look(), "opened")
        self.assertIsNotNone(page[2])

if __name__ == "__main__":
    unittest.main()
