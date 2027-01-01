"""Keeps an opened notification up to date, one second of video at a time."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import replace
from io import BytesIO
import logging
import re
from typing import Any

from PIL import Image

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util

from .alert_queue import Alert
from .graph import Graph
from .pages import _in_shape, _opened, _page
from .render import HEIGHT, WIDTH, Look, jpeg
from .sensor_history import _value

_LOGGER = logging.getLogger(__name__)

_GRAPH_SECONDS = 5  # Reading the history of a busy sensor each second is too much.
_OPEN = ("on", "open", "opening", "closing")
_NUMBER = re.compile(r"-?\d+(?:([.,])(\d+))?")


class Live:
    """Makes a page that changes, while someone watches."""

    def __init__(
        self,
        hass: HomeAssistant,
        look: Look,
        make_clip: Callable[[bytes], Awaitable[bytes | None]],
        run: Callable[[Awaitable[None]], None],
    ) -> None:
        """Set up."""
        self.hass = hass
        self._look = look
        self._make_clip = make_clip
        self._run = run
        self._height = HEIGHT
        self._watched = False
        self._page: bytes | None = None
        self._clip: bytes | None = None
        self._next = 0.0
        self._busy = False
        self._drawn: Any = None  # What the page was last drawn from.
        # How sharp to draw from now on. This changes on a slow computer.
        self.sharpness: Callable[[], float] = lambda: look.sharp

    async def async_page(self, page: bytes) -> bytes:
        """Return the newest page in the shape of `page`, or `page` if there is none."""
        with Image.open(BytesIO(page)) as image:
            # In points. A sharp page has more pixels than that.
            self._height = round(image.height * WIDTH / image.width / 2) * 2
        self._page = await self._async_draw() or page
        return self._page

    def clip(self) -> bytes | None:
        """Return the newest second, and start on the next one.

        On a slow computer, a second shows again until the next one is ready.
        """
        self._watched = True
        now = self.hass.loop.time()
        if not self._busy and now >= self._next:
            self._busy = True
            self._next = now + 0.7  # Two viewers share what is made.
            self._run(self._async_make())
        return self._clip

    async def _async_make(self) -> None:
        clip = None
        try:
            if (sharp := self.sharpness()) != self._look.sharp:
                self._look, self._drawn = replace(self._look, sharp=sharp), None
            page = await self._async_draw()
            if page and page == self._page:
                return  # What shows is still right.
            if page and (clip := await self._make_clip(page)):
                self._page, self._clip = page, clip
        except Exception:
            _LOGGER.exception("Could not update the opened notification")
        finally:
            self._busy = False
        if not clip:  # There is nothing to show, or no video, so there is no hurry.
            self._next = self.hass.loop.time() + 5

    async def _async_draw(self) -> bytes | None:
        """Return the page as it is now, or None if it cannot be drawn."""
        raise NotImplementedError


class LiveValues(Live):
    """Follows the sensors behind the words and the graph of a notification."""

    def __init__(
        self,
        hass: HomeAssistant,
        look: Look,
        make_clip: Callable[[bytes], Awaitable[bytes | None]],
        run: Callable[[Awaitable[None]], None],
        alert: Alert,
        graph: Graph | None,
        read_graph: Callable[[Alert], Awaitable[Graph | None]],
        art: Mapping[str, bytes],
    ) -> None:
        """Set up."""
        super().__init__(hass, look, make_clip, run)
        self._alert = alert
        self._graph = graph
        self._read_graph = read_graph
        self._graph_next = 0.0
        self._art = art
        self._known: dict[str, State] = {}
        self._last: bytes | None = None

    async def _async_draw(self) -> bytes | None:
        now = self.hass.loop.time()
        if self._graph and now >= self._graph_next:
            self._graph_next = now + _GRAPH_SECONDS
            until = replace(self._alert, graph_to=dt_util.utcnow().timestamp())
            self._graph = await self._read_graph(until) or self._graph
        drawn = (
            with_new_values(self._alert, self._last_known, dt_util.utcnow().timestamp()),
            self._graph,
        )
        if drawn != self._drawn:
            self._last = await self.hass.async_add_executor_job(self._draw, *drawn)
            self._drawn = drawn
        return self._last

    def _last_known(self, entity_id: str) -> State | None:
        """Return what something said last, as it may be away for a while."""
        state = self.hass.states.get(entity_id)
        if state and state.state not in ("unavailable", "unknown"):
            self._known[entity_id] = state
        return self._known.get(entity_id, state)

    def _draw(self, alert: Alert, graph: Graph | None) -> bytes:
        if self._art:
            self._look = replace(self._look, pictures=_opened(self._art, self._look))
            self._art = {}
        page = _page(alert, self._look, None, graph)
        return jpeg(_in_shape(page, self._height, self._look))


def with_new_values(
    alert: Alert, state_of: Callable[[str], State | None], now: float
) -> Alert:
    """Return an alert with what its sensors say now."""
    if alert.live and alert.details:
        sensors = dict(alert.live)
        lines = alert.details.split("\n")
        parts = [line.rpartition(": ") for line in lines]
        names = [name.strip(" -*•") for name, *_ in parts]
        for index, (name, colon, value) in enumerate(parts):
            # Two lines with one name could each be either sensor.
            sensor = sensors.get(names[index]) if names.count(names[index]) == 1 else None
            if colon and sensor and (state := state_of(sensor)):
                lines[index] = f"{name}{colon}{new_value(value, state)}"
        alert = replace(alert, details="\n".join(lines))
    if alert.live_open and (state := state_of(alert.live_open)):
        if state.state in _OPEN:
            # It was already open for a while when this was sent.
            passed = max(0, int((now - alert.sent) / 60)) if alert.sent else 0
            message = re.sub(
                r"\d+", lambda found: str(int(found[0]) + passed), alert.message, count=1
            )
            alert = replace(alert, message=message)
        elif alert.live_closed and state.state in ("off", "closed"):
            alert = replace(
                alert, message=alert.live_closed, icon="mdi:check", color="green"
            )
    return alert


def new_value(text: str, state: State) -> str:
    """Return a value such as "80%" with the number of a sensor, written the same way."""
    number = _value(state.state)
    found = _NUMBER.match(text)
    if number is None or not found or len(found[2] or "") > 2:
        return text  # $4 was worked out, and 1,234 could be a thousand or not.
    unit = str(state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or "")
    shown = text[found.end() :].strip()
    if shown and shown != unit:
        if shown != f"k{unit}" or unit not in ("W", "Wh"):
            return text  # It was worked out in a way that is not known here.
        number /= 1000
    new = f"{number:.{len(found[2] or '')}f}"
    new = new.replace(".", found[1] or ".")
    return f"{new}{text[found.end() :]}"
