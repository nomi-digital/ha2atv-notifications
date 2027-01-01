"""Shows what a music player plays, second by second, when a notification is opened."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
import logging
from typing import Any

from PIL import Image, ImageDraw, ImageOps

from homeassistant.const import ATTR_ENTITY_PICTURE
from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util

from .alert_queue import Alert
from .const import CAMERA_TIMEOUT_SECONDS
from .pages import _ART, _ART_APART, _ART_TOP, _LEFT, _RIGHT, _in_shape
from .pictures import async_entity_picture, small_picture
from .render import (
    _LINE,
    _MEDIUM,
    _SEMIBOLD,
    HEIGHT,
    WIDTH,
    Look,
    _draw_lines,
    _font,
    _paste_icon,
    _rounded,
    _shorten,
    _wrap,
    clean,
    jpeg,
)

_LOGGER = logging.getLogger(__name__)

# From when a second is drawn until it is on screen: it is made one second ahead, and
# the player has two more waiting.
_AHEAD_SECONDS = 2
_BAR = 10
_SMALL = 34
_NOTHING = ("off", "unavailable", "unknown")


@dataclass(frozen=True, slots=True)
class Song:
    """What a player plays."""

    title: str
    artist: str = ""
    album: str = ""
    player: str = ""
    duration: float | None = None


def song_of(state: State | None) -> Song | None:
    """Return what a player plays, or None if it does not tell."""
    if state is None or state.state in _NOTHING:
        return None
    its = state.attributes

    def _text(*names: str) -> str:
        found = next((its[name] for name in names if its.get(name)), "")
        return clean(str(found)).replace("\n", " ")

    if not (title := _text("media_title")):
        return None
    album = _text("media_album_name")
    return Song(
        title,
        _text("media_artist", "media_album_artist"),
        "" if album.casefold() == title.casefold() else album,
        clean(state.name),
        _number(its.get("media_duration")) or None,
    )


def position_of(state: State, now: datetime) -> float | None:
    """Return how many seconds a song has played at a moment, or None if unknown."""
    position = _number(state.attributes.get("media_position"))
    if position is None or state.state != "playing":
        return position
    since = state.attributes.get("media_position_updated_at")
    if isinstance(since, str):
        since = dt_util.parse_datetime(since)
    if not isinstance(since, datetime):
        return None  # It moves on, but not from when.
    return position + max(0, (now - dt_util.as_utc(since)).total_seconds())


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if 0 <= number < 360_000 else None


def clock(seconds: float) -> str:
    """Return a time such as 3:42 or 1:03:42."""
    minutes, second = divmod(int(seconds), 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours}:{minute:02}:{second:02}" if hours else f"{minute}:{second:02}"


def draw_song(song: Song, cover: Image.Image | None, look: Look) -> tuple[Image.Image, float]:
    """Draw all that stays the same during a song, and return where the bar goes."""
    image = Image.new("RGB", (WIDTH, HEIGHT), look.background)
    if cover is None:
        icon = Alert("", icon="mdi:music")
        _paste_icon(image, icon, _LEFT, _ART_TOP, _ART, look)
    else:
        square = ImageOps.fit(cover, (_ART, _ART), Image.Resampling.LANCZOS)
        image.paste(square, (_LEFT, _ART_TOP), _rounded((_ART, _ART), 48))
    left = _LEFT + _ART + _ART_APART
    width = _RIGHT - left
    for size in range(72, 51, -4):
        bold = _font(_SEMIBOLD, size)
        title = _wrap(song.title, bold, width)
        if len(title) == 1:
            break
    if len(title) > 2:
        title = [title[0], _shorten(title[1], bold, width)]
    medium, small = _font(_MEDIUM, 52), _font(_MEDIUM, _SMALL)
    # A space comes before each part but the first. None is where the bar goes.
    parts = [(title, bold, look.title, 0)]
    parts += [
        ([_shorten(text, medium, width)] if medium.getlength(text) > width else [text],
         medium, fill, space)
        for text, fill, space in (
            (song.artist, look.message, 8), (song.album, look.time, 4)
        )
        if text
    ]
    bar = 36 + _BAR + 14 + _SMALL * _LINE if song.duration else 0
    name = song.player
    if small.getlength(name) > width:
        name = _shorten(name, small, width)
    under = 20 + _SMALL * _LINE if name else 0
    tall = sum(len(lines) * font.size * _LINE + space for lines, font, _, space in parts)
    draw = ImageDraw.Draw(image)
    y = _ART_TOP + (_ART - tall - bar - under) / 2
    for lines, font, fill, space in parts:
        block = len(lines) * font.size * _LINE
        _draw_lines(draw, lines, font, left, y + space + block / 2, fill)
        y += space + block
    if name:
        middle = y + bar + 20 + _SMALL * _LINE / 2
        _draw_lines(draw, [name], small, left, middle, look.time)
    return image, y + 36


def draw_bar(image: Image.Image, top: float, played: float, whole: float, look: Look) -> None:
    """Draw how far a song is, with the times under it."""
    left, top = _LEFT + _ART + _ART_APART, round(top)
    width = _RIGHT - left
    played = min(played, whole)
    line = Image.new("RGB", (width, _BAR), look.line)
    line.paste(look.title, (0, 0, round(width * played / whole), _BAR))
    image.paste(line, (left, top), _rounded(line.size, _BAR // 2))
    font = _font(_MEDIUM, _SMALL)
    draw = ImageDraw.Draw(image)
    middle = top + _BAR + 14 + _SMALL * _LINE / 2
    _draw_lines(draw, [clock(played)], font, left, middle, look.time)
    # Both change at the same moment.
    rest = f"-{clock(int(whole) - int(played))}"
    _draw_lines(draw, [rest], font, _RIGHT - round(font.getlength(rest)), middle, look.time)


class Playing:
    """Makes the video of a player one second at a time, while someone watches."""

    def __init__(
        self,
        hass: HomeAssistant,
        entity_id: str,
        look: Look,
        make_clip: Callable[[bytes], Awaitable[bytes | None]],
        run: Callable[[Awaitable[None]], None],
    ) -> None:
        """Set up."""
        self.hass = hass
        self._entity_id = entity_id
        self._look = look
        self._make_clip = make_clip
        self._run = run
        self._height = HEIGHT
        self._cover: Image.Image | None = None
        self._cover_of: tuple[str, str] | None = None
        self._drawn: tuple[Song, Image.Image | None, tuple[Image.Image, float]] | None = None
        self._clip: bytes | None = None
        self._next = 0.0
        self._busy = False

    async def async_page(self, page: bytes) -> bytes:
        """Return what plays now in the shape of `page`, or `page` if nothing does."""
        with Image.open(BytesIO(page)) as image:
            self._height = image.height
        return await self._async_draw() or page

    def clip(self) -> bytes | None:
        """Return the newest second, and start on the next one.

        On a slow computer, a second shows again until the next one is ready.
        """
        now = self.hass.loop.time()
        if not self._busy and now >= self._next:
            self._busy = True
            self._next = now + 0.7  # Two viewers share what is made.
            self._run(self._async_make())
        return self._clip

    async def _async_make(self) -> None:
        try:
            page = await self._async_draw()
            clip = await self._make_clip(page) if page else None
        except Exception:
            _LOGGER.exception("Could not follow %s", self._entity_id)
            clip = None
        finally:
            self._busy = False
        if clip:
            self._clip = clip
        else:  # Nothing plays, or there is no video, so there is no hurry.
            self._next = self.hass.loop.time() + 5

    async def _async_draw(self) -> bytes | None:
        state = self.hass.states.get(self._entity_id)
        if (song := song_of(state)) is None or state is None:
            return None
        await self._async_take_cover(state, song)
        played = position_of(state, dt_util.utcnow())
        if played is not None and state.state == "playing" and self._clip is not None:
            played += _AHEAD_SECONDS
        return await self.hass.async_add_executor_job(self._draw, song, played)

    async def _async_take_cover(self, state: State, song: Song) -> None:
        address = str(state.attributes.get(ATTR_ENTITY_PICTURE) or "")
        if (cover_of := (song.title, address)) == self._cover_of:
            return
        cover = None
        try:
            async with asyncio.timeout(CAMERA_TIMEOUT_SECONDS):
                data = await async_entity_picture(self.hass, self._entity_id)
            cover = await self.hass.async_add_executor_job(self._read, data)
        except Exception as err:  # The words matter more.
            _LOGGER.debug("No picture of %s: %r", self._entity_id, err)
        self._cover, self._cover_of = cover, cover_of

    def _read(self, data: bytes) -> Image.Image:
        with Image.open(BytesIO(small_picture(data))) as picture:
            whole = picture.convert("RGBA")
        under = Image.new("RGBA", whole.size, self._look.background)
        return Image.alpha_composite(under, whole).convert("RGB")

    def _draw(self, song: Song, played: float | None) -> bytes:
        cover = self._cover
        if played is None and song.duration:
            song = Song(song.title, song.artist, song.album, song.player)
        if self._drawn is None or self._drawn[:2] != (song, cover):
            self._drawn = (song, cover, draw_song(song, cover, self._look))
        image, top = self._drawn[2]
        image = image.copy()
        if song.duration and played is not None:
            draw_bar(image, top, played, song.duration, self._look)
        return jpeg(_in_shape(image, self._height, self._look))
