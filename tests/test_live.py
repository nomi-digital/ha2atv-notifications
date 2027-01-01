"""Opened notifications that stay up to date."""

from dataclasses import asdict, replace
from io import BytesIO
import json
from types import SimpleNamespace
import unittest

from PIL import Image
from support import Alert, graph, live, render, saved_alert

LOOK = render.make_look()


def sensor(state, unit="%"):
    return SimpleNamespace(state=str(state), attributes={"unit_of_measurement": unit})


class ValueTest(unittest.TestCase):
    def test_writes_a_value_the_same_way(self):
        for text, state, unit, new in (
            ("80%", 64.4, "%", "64%"),
            ("80 %", 64.4, "%", "64 %"),
            ("239 mi", 196, "mi", "196 mi"),
            ("1.2 kWh", 2345, "Wh", "2.3 kWh"),
            ("1,2 kW", 2345, "W", "2,3 kW"),
            ("-3.5 °C", 4.25, "°C", "4.2 °C"),
            ("12", 13, "mi", "13"),
        ):
            with self.subTest(text=text):
                self.assertEqual(live.new_value(text, sensor(state, unit)), new)

    def test_leaves_what_it_does_not_understand(self):
        for text, state, unit in (
            ("80%", "unavailable", "%"),
            ("$4.20", 3, "kWh"),
            ("1,234 W", 900, "W"),
            ("Full", 3, "%"),
            ("20 mi", 32, "km"),
        ):
            with self.subTest(text=text):
                value = live.new_value(text, sensor(state, unit))
                self.assertEqual(value, text)


class AlertTest(unittest.TestCase):
    def test_follows_each_line(self):
        alert = Alert(
            "2 low",
            details="Lock: 6%\n- Hall: 11%\nTwin: 1%\nTwin: 2%\nTime: 5 min",
            live=(("Lock", "sensor.a"), ("Hall", "sensor.b"), ("Twin", "sensor.a")),
        )
        states = {"sensor.a": sensor(100)}
        new = live.with_new_values(alert, states.get, 0)
        self.assertEqual(
            new.details, "Lock: 100%\n- Hall: 11%\nTwin: 1%\nTwin: 2%\nTime: 5 min"
        )

    def test_counts_while_open_then_closes(self):
        alert = Alert(
            "Open for 10 min", sent=1000, live_open="cover.a", live_closed="Closed"
        )
        for state, now, message in (
            ("open", 1059, "Open for 10 min"),
            ("open", 1125, "Open for 12 min"),
            ("unavailable", 1125, "Open for 10 min"),
            ("closed", 1125, "Closed"),
        ):
            with self.subTest(state=state, now=now):
                new = live.with_new_values(alert, {"cover.a": sensor(state)}.get, now)
                self.assertEqual(new.message, message)
        self.assertEqual((new.icon, new.color), ("mdi:check", "green"))

    def test_survives_a_restart(self):
        alert = Alert("x", live=(("A", "sensor.a"),), live_open="cover.a")
        self.assertEqual(saved_alert(json.loads(json.dumps(asdict(alert)))), alert)


class LiveValuesTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.states = {"sensor.a": sensor(80)}
        self.time = 100.0
        self.made = []
        self.tasks = []
        self.read = []
        self.works = True

        async def _in_executor(job, *args):
            return job(*args)

        async def _make(page):
            self.made.append(page)
            return b"video %d" % len(self.made) if self.works else None

        async def _read(alert):
            self.read.append(alert)
            return None

        points = ((0, 1.0), (50, 2.0))
        self.graph = graph.Graph("Power", "W", points, 0, 100, "1", "2")
        self.follow = lambda the_graph=None: live.LiveValues(
            SimpleNamespace(
                states=SimpleNamespace(get=self.states.get),
                async_add_executor_job=_in_executor,
                loop=SimpleNamespace(time=lambda: self.time),
            ),
            LOOK,
            _make,
            self.tasks.append,
            Alert("Full", "Car", details="Battery: 80%", live=(("Battery", "sensor.a"),)),
            the_graph,
            _read,
            {},
        )

    async def _second(self, follow):
        clip = follow.clip()
        while self.tasks:
            await self.tasks.pop(0)
        self.time += 1
        return clip

    async def test_makes_video_only_when_something_changes(self):
        follow = self.follow()
        page = render.jpeg(Image.new("RGB", (1280, 880)))
        with Image.open(BytesIO(await follow.async_page(page))) as image:
            self.assertEqual(image.size, (1280, 880))
        self.assertEqual([await self._second(follow) for _ in range(3)], [None] * 3)
        self.assertEqual(self.made, [])
        self.states["sensor.a"] = sensor(64)
        await self._second(follow)
        self.assertEqual(await self._second(follow), b"video 1")
        self.assertEqual(len(self.made), 1)

    async def test_gets_less_sharp_while_someone_watches(self):
        follow = self.follow()
        follow._look = replace(follow._look, sharp=1.5)
        sharp = 1.5
        follow.sharpness = lambda: sharp
        self.states["sensor.a"] = sensor(64)
        await self._second(follow)
        sharp = 1
        await self._second(follow)
        sizes = [Image.open(BytesIO(page)).width for page in self.made[-2:]]
        self.assertEqual(sizes, [1920, 1280])

    async def test_keeps_what_a_sensor_said_last(self):
        follow = self.follow()
        for state in (80, 64, "unavailable", "unknown"):
            self.states["sensor.a"] = sensor(state)
            await self._second(follow)
        del self.states["sensor.a"]
        await self._second(follow)
        self.assertEqual(len(self.made), 2)

    async def test_tries_again_later_without_video(self):
        follow = self.follow()
        self.works = False
        for _ in range(4):
            await self._second(follow)
        self.assertEqual(len(self.made), 1)
        self.works = True
        self.time += 5
        await self._second(follow)
        self.assertEqual(await self._second(follow), b"video 2")

    async def test_reads_a_graph_now_and_then_and_keeps_it(self):
        follow = self.follow(self.graph)
        for _ in range(7):
            await self._second(follow)
        self.assertEqual(len(self.read), 2)
        self.assertEqual(len(self.made), 1)
