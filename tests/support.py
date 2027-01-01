"""Loads the parts that need no running Home Assistant."""

import importlib
from pathlib import Path
import sys
import types

PACKAGE = Path(__file__).parents[1] / "custom_components" / "ha2atv_notifications"
_package = types.ModuleType("alerts_under_test")
_package.__path__ = [str(PACKAGE)]
sys.modules["alerts_under_test"] = _package

alert_queue = importlib.import_module("alerts_under_test.alert_queue")
categories = importlib.import_module("alerts_under_test.categories")
emoji = importlib.import_module("alerts_under_test.emoji")
figures = importlib.import_module("alerts_under_test.figures")
graph = importlib.import_module("alerts_under_test.graph")
live = importlib.import_module("alerts_under_test.live")
pages = importlib.import_module("alerts_under_test.pages")
plain_text = importlib.import_module("alerts_under_test.plain_text")
quiet = importlib.import_module("alerts_under_test.quiet")
pictures = importlib.import_module("alerts_under_test.pictures")
playing = importlib.import_module("alerts_under_test.playing")
ready_made = importlib.import_module("alerts_under_test.ready_made")
render = importlib.import_module("alerts_under_test.render")
repeats = importlib.import_module("alerts_under_test.repeats")
sharpness = importlib.import_module("alerts_under_test.sharpness")
sheet = importlib.import_module("alerts_under_test.sheet")
words = importlib.import_module("alerts_under_test.words")
Alert = alert_queue.Alert
AlertQueue = alert_queue.AlertQueue
saved_alert = alert_queue.saved_alert
