"""Quiet hours, what they hold, and how it shows afterwards."""

from datetime import time
import json
import unittest

from support import Alert, alert_queue, pages, quiet, render

LOOK = render.make_look()


def some(count):
    return [Alert(f"Message {n}", f"Title {n}", time="23:10", sent=n + 1) for n in range(count)]


class QuietTest(unittest.TestCase):
    def test_the_hours_may_go_past_midnight(self):
        ten, seven, noon = time(22), time(7), time(12)
        for now, expected in ((ten, True), (time(0), True), (time(6, 59), True), (seven, False), (noon, False)):
            self.assertEqual(quiet.is_quiet(now, ten, seven), expected)
        self.assertTrue(quiet.is_quiet(noon, seven, ten))
        self.assertFalse(quiet.is_quiet(ten, seven, ten))
        self.assertFalse(quiet.is_quiet(seven, seven, seven))

    def test_held_alerts_survive_a_restart_in_order(self):
        held = quiet.Held()
        for alert in some(3):
            held.add("main", alert)
        held.add("bedroom", some(1)[0])
        saved = json.loads(json.dumps(held.data()))
        after = quiet.Held()
        after.add("main", Alert("Later"))
        after.load(saved)
        taken = after.take()
        self.assertEqual(taken["main"], [*some(3), Alert("Later")])
        self.assertEqual(taken["bedroom"], some(1))
        self.assertFalse(after)

    def test_each_doorbell_has_a_limit_of_its_own(self):
        held = quiet.Held()
        for alert in some(quiet.MAX_HELD):
            self.assertTrue(held.add("main", alert))
        self.assertFalse(held.add("main", Alert("One more")))
        self.assertTrue(held.add("bedroom", Alert("One more")))

    def test_a_group_can_be_saved_and_repeated(self):
        group = quiet.together(some(5), "Quiet hours", "{count} notifications", 9)
        self.assertEqual(group.message, "5 notifications")
        from dataclasses import asdict

        again = alert_queue.saved_alert(json.loads(json.dumps(asdict(group))))
        self.assertEqual(again, group)
        hash(again)

    def test_one_alone_keeps_its_details(self):
        alert = Alert("Done", details="A: 1", graph="sensor.a", graph_to=5)
        alone = quiet.together([alert], "Quiet hours", "{count}", 9)
        self.assertEqual((alone.details, alone.graph_to, alone.sent), ("A: 1", 5, 9))

    def test_any_number_shows_in_one_notification(self):
        for count in (2, 3, 4, 9, 10, 11, 50):
            group = quiet.together(some(count), "Quiet hours", "{count} notifications", 9)
            for details in ("opened", "notification", "off"):
                with self.subTest(count=count, details=details):
                    image, shown, page = pages.draw([group, Alert("Next")], LOOK, details)
                    self.assertEqual(shown, 1)
                    self.assertTrue(image and page)
