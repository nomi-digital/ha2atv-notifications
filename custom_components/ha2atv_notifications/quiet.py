"""Holds notifications during quiet hours."""

from dataclasses import asdict, replace
from datetime import time
from typing import Any

from .alert_queue import Alert, saved_alert

MAX_HELD = 50


def is_quiet(now: time, since: time, until: time) -> bool:
    """Return whether `now` is in quiet hours, which may go past midnight."""
    if since <= until:
        return since <= now < until
    return now >= since or now < until


class Held:
    """The notifications held for later, and the doorbell each one is for."""

    def __init__(self) -> None:
        """Start without any."""
        self._held: list[tuple[str, Alert]] = []

    def __bool__(self) -> bool:
        """Return whether any are held."""
        return bool(self._held)

    @property
    def alerts(self) -> list[Alert]:
        """Return every notification that is held."""
        return [alert for _, alert in self._held]

    def add(self, doorbell: str, alert: Alert) -> bool:
        """Hold an alert, or return False if there are too many."""
        if sum(key == doorbell for key, _ in self._held) >= MAX_HELD:
            return False
        self._held.append((doorbell, alert))
        return True

    def take(self) -> dict[str, list[Alert]]:
        """Return what is held for each doorbell, and hold it no longer."""
        found: dict[str, list[Alert]] = {}
        for doorbell, alert in self._held:
            found.setdefault(doorbell, []).append(alert)
        self._held = []
        return found

    def load(self, saved: list[dict[str, Any]]) -> None:
        """Bring back what was held, before anything that came in since."""
        self._held[:0] = [
            (one["doorbell"], saved_alert(one["alert"])) for one in saved
        ]

    def data(self) -> list[dict[str, Any]]:
        """Return what to save."""
        return [
            {"doorbell": doorbell, "alert": asdict(alert)}
            for doorbell, alert in self._held
        ]


def together(alerts: list[Alert], title: str, message: str, now: float) -> Alert:
    """Return one alert for all that were held. `message` has a place for how many."""
    if len(alerts) == 1:
        return replace(alerts[0], sent=now)
    return Alert(
        message.format(count=len(alerts)),
        title,
        "mdi:weather-night",
        sent=now,
        others=tuple(alerts),
    )
