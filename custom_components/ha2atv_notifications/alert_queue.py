"""Decides when each alert is shown, so close-together alerts are never lost."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, fields
import logging
from typing import Any

from .const import MAX_WAITING

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Alert:
    """One message for the television."""

    message: str
    title: str | None = None
    icon: str | None = None  # Such as mdi:fan, or emoji: and an emoji.
    time: str | None = None
    color: str | None = None
    urgent: bool = False  # Goes ahead of those that are not.
    sent: float = 0  # When it arrived, in seconds since 1970.
    repeat: bool = False  # Shows again until someone closes it.
    details: str | None = None  # More to read when it is opened.
    picture: str | None = None  # The key of a camera picture kept with it.
    art: str | None = None  # The key of a picture to show in place of the icon.
    player: str | None = None  # The music player to follow when it is opened.
    # Which sensor each line of the details is from, by the name on that line.
    live: tuple[tuple[str, str], ...] | None = None
    live_open: str | None = None  # What is open, and the words for when it closes.
    live_closed: str | None = None
    graph: str | None = None  # The id of a sensor to draw when it is opened.
    graph_from: float = 0  # In seconds since 1970, like `sent`.
    graph_to: float = 0
    others: tuple[Alert, ...] | None = None  # Those that this one stands for.


def saved_alert(saved: dict[str, Any]) -> Alert:
    """Return an alert as it was. A later version may have saved more than this knows."""
    known = {field.name for field in fields(Alert)}
    kept = {key: value for key, value in saved.items() if key in known}
    if others := kept.get("others"):
        kept["others"] = tuple(saved_alert(one) for one in others)
    if live := kept.get("live"):
        kept["live"] = tuple((name, sensor) for name, sensor in live)
    return Alert(**kept)


class AlertQueue:
    """Shows an alert at once, or holds it until the current pop-up is over.

    `show` draws and rings for as many of the waiting alerts as fit, and returns
    how many it showed. `call_later` runs a callback once the pop-up is over and
    returns a function that cancels it. `run` starts a coroutine in the background.
    `blocked` tells whether another queue has a pop-up on the same screen, and
    `freed` is called when this queue's pop-up is over, so that others can go on.
    `quiet` is called when a pop-up is over and nothing in this queue follows it.
    """

    def __init__(
        self,
        show: Callable[[list[Alert]], Awaitable[int]],
        call_later: Callable[[Callable[[], None]], Callable[[], None]],
        run: Callable[[Awaitable[None]], None],
        blocked: Callable[[], bool] = lambda: False,
        freed: Callable[[], None] = lambda: None,
        quiet: Callable[[], None] = lambda: None,
    ) -> None:
        """Set up an empty queue."""
        self._show = show
        self._call_later = call_later
        self._run = run
        self._blocked = blocked
        self._freed = freed
        self._quiet = quiet
        self._full = False
        self._waiting: list[Alert] = []
        self._showing = False
        self._cancel_timer: Callable[[], None] | None = None
        self._stopped = False

    @property
    def busy(self) -> bool:
        """Return whether a new alert would have to wait."""
        return self._showing or self._cancel_timer is not None

    @property
    def stopped(self) -> bool:
        """Return whether the queue has been stopped."""
        return self._stopped

    @property
    def waiting(self) -> list[Alert]:
        """Return the alerts that have not been shown yet."""
        return list(self._waiting)

    def restore(self, alerts: list[Alert]) -> None:
        """Bring back alerts that were waiting when the last queue stopped."""
        self._waiting[:0] = alerts
        del self._waiting[MAX_WAITING:]

    def drop(self, alert: Alert) -> None:
        """Take out an alert that no longer needs to be shown."""
        self._waiting = [held for held in self._waiting if held != alert]

    def resume(self) -> None:
        """Show restored alerts once a pop-up from before the restart must be over."""
        if self._waiting and not self.busy and not self._stopped:
            self._cancel_timer = self._call_later(self._popup_over)

    async def async_add(self, alert: Alert) -> None:
        """Show an alert now if the screen is free, otherwise hold it if there is room."""
        first_other = next(
            (i for i, held in enumerate(self._waiting) if not held.urgent),
            len(self._waiting),
        )
        no_room = len(self._waiting) >= MAX_WAITING
        if no_room and alert.urgent and first_other < len(self._waiting):
            self._waiting.pop()  # The last one is never urgent here.
            no_room = False
        if no_room:
            if not self._full:
                _LOGGER.warning("Too many alerts are waiting, so some will not show")
            self._full = True
            return
        self._full = False
        self._waiting.insert(
            first_other if alert.urgent else len(self._waiting), alert
        )
        if self._may_show():
            await self._async_show_waiting()

    def stop(self) -> None:
        """Stop the timer. Alerts not shown yet stay in `waiting`."""
        self._stopped = True
        if self._cancel_timer is not None:
            self._cancel_timer()
            self._cancel_timer = None

    async def _async_show_waiting(self) -> None:
        self._showing = True
        shown = None  # If drawing fails, drop only the first alert so the rest still show.
        alerts = list(self._waiting)
        try:
            shown = await self._show(alerts)
        finally:
            self._showing = False
            if not self._stopped:
                # An urgent one may have come in front of these in the meantime.
                done = {id(alert) for alert in alerts[: shown or 1]}
                self._waiting = [held for held in self._waiting if id(held) not in done]
                if shown == 0:  # It was stopped first, so nothing is on screen.
                    self._popup_over()
                else:
                    self._cancel_timer = self._call_later(self._popup_over)

    def _may_show(self) -> bool:
        return not (self.busy or self._stopped or self._blocked())

    def go_on(self) -> None:
        """Show what is waiting if the screen is free."""
        if self._waiting and self._may_show():
            self._run(self._async_show_in_background())

    def _popup_over(self) -> None:
        self._cancel_timer = None
        self._freed()
        self.go_on()
        if not self._waiting:
            self._quiet()

    async def _async_show_in_background(self) -> None:
        # An alert may have taken the screen between the timer and this task.
        if not self._waiting or not self._may_show():
            return
        try:
            await self._async_show_waiting()
        except Exception:
            _LOGGER.exception("Could not show a waiting alert")
