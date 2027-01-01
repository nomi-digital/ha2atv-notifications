"""The graph in an opened notification."""

from dataclasses import replace
import unittest

from PIL import Image, ImageChops

from support import Alert, graph, pages, render, sheet

LOOK = render.make_look()
BOX = (64, 196, 1216, 548)
WASH = graph.Graph(
    "Power", "W", ((0, 5), (10, 2100), (30, 200), (70, 400), (78, 2)), 0, 80, "3:00", "4:20", "Peak {value}"
)


class GraphTest(unittest.TestCase):
    def test_each_part_is_an_average_over_time(self):
        made = replace(WASH, points=((0, 0), (5, 10), (10, 20)), end=20)
        self.assertEqual(graph.steps(made, 2), [5, 20])
        self.assertEqual(graph.steps(replace(made, points=((10, 20),)), 2), [None, 20])
        self.assertEqual(graph.steps(replace(made, points=((-50, 4),)), 2), [4, 4])
        self.assertEqual(graph.steps(replace(made, points=()), 2), [])
        self.assertEqual(graph.steps(replace(made, end=0), 2), [])

    def test_labels(self):
        for unit, values, comma, expected in (
            ("W", (0, 2100), False, "Peak 2.1 kW"),
            ("W", (0, 850), True, "Peak 850 W"),
            ("°C", (18, 24.5), True, "18 – 24,5 °C"),
            ("°C", (-5, 3), False, "-5 – 3 °C"),
            ("°C", (20, 20), False, "20 °C"),
            ("", (0, 3), False, "Peak 3"),
        ):
            made = replace(WASH, unit=unit, comma=comma, points=tuple(enumerate(values)))
            self.assertEqual(graph.labels(made)[0], expected)

    def test_nothing_leaves_the_box(self):
        rows = [("Time", "1 h 20 min"), ("Energy", "0.9 kWh"), ("Cost", "$0.11"), ("A", "1"), ("B", "2")]
        for count in range(6):
            for made in (WASH, replace(WASH, name="A very long name " * 9), replace(WASH, points=((0, 7),))):
                page = sheet.Sheet(LOOK)
                self.assertTrue(graph.draw_graph(page, Alert("x"), made, rows[:count], BOX, LOOK))
                image = page.image
                used = ImageChops.difference(image, Image.new("RGB", image.size, LOOK.background)).getbbox()
                self.assertTrue(used[0] >= BOX[0] and used[1] >= BOX[1] - 4, used)
                self.assertTrue(used[2] <= BOX[2] + 2 and used[3] <= BOX[3] + 4, used)

    def test_details_that_do_not_fit_beside_it_come_first(self):
        for details, fits in (
            (None, True),
            ("Time: 1 h 20 min", True),
            ("Time: 1 h\nEnergy: 1 kWh", True),
            ("The wash is done.", True),
            ("word " * 200, False),
            ("\n".join(f"V{n}: {n}" for n in range(9)), False),
        ):
            alert = Alert("Finished", "Washer", details=details)
            plain = pages._page(alert, LOOK, None).image
            drawn = pages._page(alert, LOOK, None, WASH).image
            self.assertEqual(ImageChops.difference(plain, drawn).getbbox() is not None, fits, details)

    def test_a_graph_shows_by_itself(self):
        alerts = [Alert("One", graph="sensor.a"), Alert("Two")]
        self.assertEqual(pages.draw(alerts, LOOK, "opened", None, "", WASH)[1], 1)
        self.assertEqual(pages.draw(alerts[::-1], LOOK, "opened")[1], 1)
