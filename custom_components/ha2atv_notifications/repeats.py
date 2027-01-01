"""Shows urgent alerts again until someone closes them."""

from collections.abc import Callable, Hashable

from .alert_queue import Alert
from .const import MAX_WAITING, REPEAT_LIMIT_SECONDS, REPEAT_SECONDS
from .emoji import split_emoji

# Apple TV ends the video itself after about 30 seconds. One that ends sooner was
# closed by a person. One that ends at once did not work.
CLOSED_AFTER_SECONDS = 1.5
CLOSED_BEFORE_SECONDS = 29


def was_closed(seconds: float, report: bytes) -> bool:
    """Return whether a person closed a video that played for this long.

    `report` is the last part of what the player wrote. A player that was told to
    stop says so at the end, and one that failed does not.
    """
    return (
        CLOSED_AFTER_SECONDS < seconds < CLOSED_BEFORE_SECONDS
        and b"progress=end" in report
    )


def _name(title: str) -> str:
    return split_emoji(title)[1].strip().casefold()


class Repeats:
    """Keeps which alerts repeat, for every doorbell together.

    `later` runs a callback after some seconds and returns a function that cancels it.
    `stopped` is called when an alert no longer repeats, with whether it was closed.
    """

    def __init__(
        self,
        later: Callable[[float, Callable[[], None]], Callable[[], None]],
        stopped: Callable[[Alert, bool], None],
    ) -> None:
        """Set up without any alerts."""
        self._later = later
        self._stopped = stopped
        self._keys: dict[Alert, Hashable] = {}
        self._timers: dict[Alert, list[Callable[[], None]]] = {}

    def __contains__(self, alert: object) -> bool:
        """Return whether an alert still repeats."""
        return alert in self._keys

    def add(self, alert: Alert, key: Hashable = None, age: float = 0) -> None:
        """Repeat an alert, in place of an earlier one with the same key."""
        if alert in self._keys or age >= REPEAT_LIMIT_SECONDS:
            return
        if key is not None:
            for old in [held for held, its in self._keys.items() if its == key]:
                self.stop(old)
        if len(self._keys) >= MAX_WAITING:
            return  # It still shows once.
        self._keys[alert] = key
        self._timers[alert] = [
            self._later(
                REPEAT_LIMIT_SECONDS - age, lambda: self.stop(alert, closed=False)
            )
        ]

    def shown(self, alert: Alert, again: Callable[[], None]) -> None:
        """Call `again` in a while, unless the alert is closed before that."""
        if alert in self._keys:
            self._timers[alert].append(self._later(REPEAT_SECONDS, again))

    def stop(self, alert: Alert, closed: bool = True) -> None:
        """Do not show an alert again."""
        if alert not in self._keys:
            return
        del self._keys[alert]
        for cancel in self._timers.pop(alert):
            cancel()
        self._stopped(alert, closed)

    def stop_all(self, title: str | None = None) -> None:
        """Stop every alert, or only those with this title, with or without an emoji."""
        for alert in list(self._keys):
            if title is None or _name(alert.title or "") == _name(title):
                self.stop(alert)

    def pause(self) -> None:
        """Cancel the timers, and remember what was repeating."""
        for timers in self._timers.values():
            while timers:
                timers.pop()()
