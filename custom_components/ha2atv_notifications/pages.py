"""Draws what an alert shows when it is opened full screen."""

from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import replace
from io import BytesIO
import re

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .alert_queue import Alert
from .const import DETAILS_IN_NOTIFICATION, DETAILS_OFF
from .figures import draw_figures
from .graph import Graph, draw_graph
from .render import (
    _LINE,
    _MEDIUM,
    _SEMIBOLD,
    HEIGHT,
    WIDTH,
    Color,
    Look,
    _draw_lines,
    _font,
    _paste_icon,
    _rounded,
    _shorten,
    _splits_a_word,
    _wrap,
    clean,
    draw_alerts,
    jpeg,
)

_LEFT = 64
_RIGHT = WIDTH - _LEFT
_TOP = 36
_TILE = 76
_TALL_TILE = 100  # Beside a title with a message under it.
_HEAD = 132  # Where the line under the title is.
# Apple TV writes the name of the camera from 620 down. This leaves space above it.
_BOTTOM = 548
_LARGEST, _SMALLEST = 44, 30
_LARGEST_TEXT = 72  # For details in sentences.
_LARGEST_ALONE = 84  # For a message without details.
_LARGEST_ROW, _SMALLEST_ROW = 72, 40  # For a list of alerts.
_ROW_SPACE = 0.85  # Between the words of two alerts, for a font size of 1.
_TIME_SIZE = 44
_SMALLEST_ROWS = 34  # In one column, before a list gets two.
_ROW = 1.62  # The height of a row in a list, for a font size of 1.
_LONGEST_VALUE = 24
_SHORTEST_NAME = 150  # In two columns, for names that have to be shortened.
_MAX_CHARS = 2000
_MOST_ON_PAGE = 1200  # A little over what fits in the smallest size.
_MOST_LINES = 10  # In a long list of alerts.
_BULLET = re.compile(r"[•\s]*(?:-\s*(?!\d))?")  # But not the minus of a number.
# For a picture in place of an icon, large beside the words.
_ART = 448
_ART_TOP = 68
_ART_APART = 56
_ART_TITLE, _ART_MESSAGE, _ART_SMALL = 72, 52, 40
_LIGHT = (235, 235, 240)
_WHITE = (255, 255, 255)


def draw(
    alerts: list[Alert],
    look: Look,
    details: str,
    picture: bytes | None = None,
    more: str = "",
    graph: Graph | None = None,
    art: Mapping[str, bytes] | None = None,
) -> tuple[bytes, int, bytes | None]:
    """Draw as many alerts as fit, and the page they open to.

    `picture` is the camera picture of the first alert. An alert with more to see
    shows by itself, so that opening it is clear. `more` says that there is more.
    `graph` is what the sensor of the first alert did. `art` has the pictures that
    show in place of icons.
    """
    if art:
        look = replace(look, pictures=_opened(art, look))
    if alerts[0].others:
        return _draw_held(alerts[0], look, more)
    if details == DETAILS_OFF:
        picture = graph = None
        alerts = [
            replace(one, details=None, picture=None, graph=None) for one in alerts
        ]
    first = alerts[0]
    has_more = bool(first.details or picture or graph)
    if has_more:
        alerts = alerts[:1]
        if details == DETAILS_IN_NOTIFICATION:
            if picture:
                small = _camera_page(first, look, picture, small=True)
                return jpeg(small), 1, jpeg(_page(first, look, picture))
            has_more = bool(graph)
            text = "\n".join(part for part in (first.message, first.details) if part)
            alerts = [replace(first, message=text)]
    else:
        those = (i for i, one in enumerate(alerts) if i and _by_itself(one))
        alerts = alerts[: next(those, len(alerts))]
    image, count, _ = draw_alerts(
        alerts, look, whole=True, more=more, has_more=has_more
    )
    page = _list_page(alerts[:count], look) if count > 1 else _page(first, look, picture, graph)
    with Image.open(BytesIO(image)) as card:
        return image, count, jpeg(_in_shape(page, card.height, look))


def _opened(art: Mapping[str, bytes], look: Look) -> dict[str, Image.Image]:
    """Return the pictures that can be read, on the background if they are see-through."""
    found = {}
    for key, data in art.items():
        try:
            with Image.open(BytesIO(data)) as picture:
                whole = picture.convert("RGBA")
        except (OSError, ValueError):
            continue
        under = Image.new("RGBA", whole.size, look.background)
        found[key] = Image.alpha_composite(under, whole).convert("RGB")
    return found


def _by_itself(alert: Alert) -> bool:
    return bool(alert.details or alert.picture or alert.graph or alert.others)


def _draw_held(alert: Alert, look: Look, more: str) -> tuple[bytes, int, bytes]:
    """Draw alerts held for later: as a list, or how many there are if it is too long."""
    others = list(alert.others or ())
    image, count, _ = draw_alerts(others, look, whole=True, more=more)
    if count == len(others):
        page = _list_page(others, look)
    else:
        summary = replace(alert, others=None)
        image, *_ = draw_alerts([summary], look, whole=True, more=more, has_more=True)
        page = _long_list_page(others, look)
    with Image.open(BytesIO(image)) as card:
        return image, 1, jpeg(_in_shape(page, card.height, look))


def _long_list_page(alerts: list[Alert], look: Look) -> Image.Image:
    """Draw many alerts, each on one line, and how many more there are."""
    image = Image.new("RGB", (WIDTH, HEIGHT), look.background)
    draw = ImageDraw.Draw(image)
    left_out = 0
    if len(alerts) > _MOST_LINES:
        left_out = len(alerts) - _MOST_LINES + 1
        alerts = alerts[: _MOST_LINES - 1]
    row = (_BOTTOM - _TOP) / (len(alerts) + bool(left_out))
    size = min(44, int(row * 0.62))
    tile = round(row * 0.76)
    heavy, medium = _font(_SEMIBOLD, size), _font(_MEDIUM, size)
    start = _LEFT + tile + 24
    middle = _TOP + row / 2
    for alert in alerts:
        _paste_icon(image, alert, _LEFT, round(middle - tile / 2), tile, look)
        room = _RIGHT - start
        if alert.time:
            wide = round(medium.getlength(alert.time))
            _draw_lines(draw, [alert.time], medium, _RIGHT - wide, middle, look.time)
            room -= wide + 32
        title = clean(alert.title or "").replace("\n", " ")
        message = clean(alert.message, _MAX_CHARS).replace("\n", " ") or look.fallback
        spot = start
        if title:
            if heavy.getlength(title) > room:
                title = _shorten(title, heavy, room)
            _draw_lines(draw, [title], heavy, spot, middle, look.title)
            wide = round(heavy.getlength(title) + size * 0.5)
            spot += wide
            room -= wide
        if room > size * 3:
            if medium.getlength(message) > room:
                message = _shorten(message, medium, room)
            _draw_lines(draw, [message], medium, spot, middle, look.message)
        middle += row
    if left_out:
        _draw_lines(draw, [f"+{left_out}"], medium, start, middle, look.time)
    return image


def _in_shape(page: Image.Image, height: int, look: Look) -> Image.Image:
    """Return a page in the shape of the notification it follows.

    Apple TV keeps the shape a video starts with. Full screen, it cuts as much from
    the top as from the bottom of a video that is too tall.
    """
    if height == page.height:
        return page
    tall = Image.new("RGB", (WIDTH, height), look.background)
    tall.paste(page, (0, (height - page.height) // 2))
    return tall


def _list_page(alerts: list[Alert], look: Look) -> Image.Image:
    """Draw a list of alerts above the words Apple TV adds, as large as they fit."""
    image = Image.new("RGB", (WIDTH, HEIGHT), look.background)
    row = (_BOTTOM - _TOP) / len(alerts)
    for size in range(_LARGEST_ROW, _SMALLEST_ROW - 1, -4):
        rows = [_row(alert, look, size, row) for alert in alerts]
        if all(whole for _, whole in rows):
            break
    draw = ImageDraw.Draw(image)
    tile = _row_tile(size)
    left = _LEFT + tile + 32
    time = _font(_MEDIUM, size)
    for index, (alert, (words, _)) in enumerate(zip(alerts, rows, strict=True)):
        top = _TOP + index * row
        if index:
            draw.rectangle((left, round(top), _RIGHT, round(top) + 1), fill=look.line)
        _paste_icon(image, alert, _LEFT, round(top + (row - tile) / 2), tile, look)
        middle = top + (row - (len(words) - 1) * size * _LINE) / 2
        if alert.time:
            start = _RIGHT - round(time.getlength(alert.time))
            _draw_lines(draw, [alert.time], time, start, middle, look.time)
        for line, font, fill in words:
            _draw_lines(draw, [line], font, left, middle, fill)
            middle += size * _LINE
    return image


def _row_tile(size: int) -> int:
    return round(size * 1.6)


def _row(
    alert: Alert, look: Look, size: int, tall: float
) -> tuple[list[tuple[str, ImageFont.FreeTypeFont, Color]], bool]:
    """Return the lines of an alert in a list, and whether all of it fits."""
    title = clean(alert.title or "").replace("\n", " ")
    message = clean(alert.message, _MAX_CHARS) or look.fallback
    width = _RIGHT - _LEFT - _row_tile(size) - 32
    if alert.time:
        width -= round(_font(_MEDIUM, size).getlength(alert.time)) + 32
    words = []
    # Long words get the space instead, in the smallest size.
    space = size * _ROW_SPACE if size > _SMALLEST_ROW else 24
    whole = _row_tile(size) + space <= tall
    if title:
        line, font = _one_line(title, _SEMIBOLD, size, width)
        words.append((line, font, look.title))
        whole = whole and font.size == size
    font = _font(_MEDIUM if title else _SEMIBOLD, size)
    most = int((tall - space) / (size * _LINE)) - len(words)
    whole = whole and len(_wrap(message, font, width)) <= most
    most = max(1, most)
    fill = look.message if title else look.title
    words += [(line, font, fill) for line in _first_lines(message, font, width, most)]
    return words, whole


def as_list(text: str, least: int = 2) -> list[tuple[str, str]] | None:
    """Return the names and values of a list such as "Hall: 8%", or None."""
    rows = []
    for line in text.split("\n"):
        name, colon, value = _BULLET.sub("", line, count=1).rpartition(": ")
        if not colon or not name or len(value) > _LONGEST_VALUE:
            return None
        rows.append((name.strip(), value.strip()))
    return rows if len(rows) >= least else None


def _page(
    alert: Alert, look: Look, picture: bytes | None, graph: Graph | None = None
) -> Image.Image:
    if picture:
        return _camera_page(alert, look, picture)
    if (art := look.pictures.get(alert.art or "")) is not None and not graph:
        if (page := _art_page(alert, look, art)) is not None:
            return page
    image = Image.new("RGB", (WIDTH, HEIGHT), look.background)
    draw = ImageDraw.Draw(image)
    title = clean(alert.title or "").replace("\n", " ")
    message = clean(alert.message, _MAX_CHARS)
    details = clean(alert.details or "", _MAX_CHARS)
    if not title and details and _fits(message, 40, _RIGHT - _LEFT - 340):
        title, message = message, ""
    room = _RIGHT - _LEFT
    if alert.time:
        font = _font(_MEDIUM, _TIME_SIZE)
        middle = _TOP + _TILE / 2
        wide = round(font.getlength(alert.time))
        _draw_lines(draw, [alert.time], font, _RIGHT - wide, middle, look.time)
        room -= wide + 32
    # A short message goes under the title, which leaves more space for the details.
    beside = _TALL_TILE + 24 if look.icon_size else 0
    under = bool(title and (details or graph) and message) and _fits(message, 36, room - beside)
    if beside:
        tile = _TALL_TILE if under else _TILE
        _paste_icon(image, alert, _LEFT, _TOP, tile, look)
        beside = tile + 24
    room -= beside
    if title:
        line, font = _one_line(title, _SEMIBOLD, 50 if under else 56, room)
        middle = _TOP + (26 if under else _TILE / 2)
        _draw_lines(draw, [line], font, _LEFT + beside, middle, look.title)
    head = _HEAD
    if under:
        font = _font(_MEDIUM, 36)
        _draw_lines(draw, [message], font, _LEFT + beside, _TOP + 78, look.time)
        message, head = "", _HEAD + 24
    draw.rectangle((_LEFT, head, _RIGHT, head + 1), fill=look.line)
    top = head + (36 if under else 20)
    if message and (details or graph):
        font = _font(_MEDIUM, 40)
        lines = _first_lines(message, font, _RIGHT - _LEFT, 3)
        block = len(lines) * 40 * _LINE
        _draw_lines(draw, lines, font, _LEFT, top + block / 2, look.time)
        top += round(block) + 12
    if graph and _draw_with_graph(image, alert, graph, details, top, look):
        return image
    if rows := as_list(details):
        box = (_LEFT, top + 4, _RIGHT, _BOTTOM)
        if not draw_figures(image, alert, rows, box, look):
            _draw_list(draw, rows, top, look)
    else:
        largest = _LARGEST_TEXT if details else _LARGEST_ALONE
        _draw_text(draw, details or message or look.fallback, top, look, largest)
    return image


def _art_page(alert: Alert, look: Look, art: Image.Image) -> Image.Image | None:
    """Draw a large picture with the words beside it, or return None if they need more."""
    if not 0.5 <= art.width / art.height <= 1.6:
        art = ImageOps.fit(art, (_ART, _ART), centering=(0.5, 0.3))
    art = ImageOps.contain(art, (_ART, _ART), Image.Resampling.LANCZOS)
    image = Image.new("RGB", (WIDTH, HEIGHT), look.background)
    up = _ART_TOP + (_ART - art.height) // 2
    image.paste(art, (_LEFT, up), _rounded(art.size, 48))
    left = _LEFT + art.width + _ART_APART
    width = _RIGHT - left
    title = clean(alert.title or "").replace("\n", " ")
    message = clean(alert.message, _MAX_CHARS)
    details = clean(alert.details or "", _MAX_CHARS)
    if not title and not message and not details:
        message = look.fallback
    for scale in (1, 0.9, 0.8, 0.7):
        # A space comes before each part but the first.
        parts = [
            (text, _font(path, round(size * scale)), fill, space)
            for text, path, size, fill, space in (
                (title, _SEMIBOLD, _ART_TITLE, look.title, 0),
                (message, _MEDIUM, _ART_MESSAGE, look.message, 12),
                (details, _MEDIUM, _ART_SMALL, look.message, 24),
                (alert.time, _MEDIUM, _ART_SMALL, look.time, 20),
            )
            if text
        ]
        if any(_splits_a_word(text, font, width) for text, font, *_ in parts):
            continue
        blocks = [
            (_wrap(text, font, width), font, fill, space if index else 0)
            for index, (text, font, fill, space) in enumerate(parts)
        ]
        tall = sum(len(lines) * font.size * _LINE + space for lines, font, _, space in blocks)
        if tall <= _BOTTOM - _TOP:
            break
    else:
        return None
    draw = ImageDraw.Draw(image)
    y = _ART_TOP + (_ART - tall) / 2
    for lines, font, fill, space in blocks:
        block = len(lines) * font.size * _LINE
        _draw_lines(draw, lines, font, left, y + space + block / 2, fill)
        y += space + block
    return image


def _draw_with_graph(
    image: Image.Image, alert: Alert, graph: Graph, details: str, top: int, look: Look
) -> bool:
    """Draw a graph with the details, or return False if they need all the space."""
    rows = as_list(details, 1) if details else []
    lines = []
    font = _font(_MEDIUM, 40)
    if rows is None:
        lines = _wrap(details, font, _RIGHT - _LEFT)
        if len(lines) > 2:
            return False
    above = round(len(lines) * 40 * _LINE) + 12 if lines else 0
    box = (_LEFT, top + 4 + above, _RIGHT, _BOTTOM)
    if not draw_graph(image, alert, graph, rows or [], box, look):
        return False
    if lines:
        middle = top + (above - 12) / 2
        draw = ImageDraw.Draw(image)
        _draw_lines(draw, lines, font, _LEFT, middle, look.message)
    return True


def _fits(text: str, size: int, width: int) -> bool:
    return "\n" not in text and _font(_SEMIBOLD, size).getlength(text) <= width


def _first_lines(
    text: str, font: ImageFont.FreeTypeFont, width: int, most: int
) -> list[str]:
    lines = _wrap(text, font, width)
    if len(lines) > most:
        lines = [*lines[: most - 1], _shorten(lines[most - 1], font, width)]
    return lines


def _one_line(
    text: str, path: str, largest: int, width: int
) -> tuple[str, ImageFont.FreeTypeFont]:
    for size in range(largest, _SMALLEST, -2):
        font = _font(path, size)
        if font.getlength(text) <= width:
            return text, font
    font = _font(path, _SMALLEST)
    fits = font.getlength(text) <= width
    return text if fits else _shorten(text, font, width), font


def _draw_text(
    draw: ImageDraw.ImageDraw, text: str, top: int, look: Look, largest: int
) -> None:
    """Draw the words as large as they fit, or shortened if they are too many."""
    width = _RIGHT - _LEFT
    if len(text) > _MOST_ON_PAGE:
        text = f"{text[:_MOST_ON_PAGE].rstrip()}…"
    sizes = range(_SMALLEST, largest + 1, 2)

    def _too_tall(size: int) -> bool:
        lines = _wrap(text, _font(_MEDIUM, size), width)
        return len(lines) * size * _LINE > _BOTTOM - top

    size = sizes[max(0, bisect_left(sizes, True, key=_too_tall) - 1)]
    font = _font(_MEDIUM, size)
    lines = _wrap(text, font, width)
    if len(lines) * size * _LINE > _BOTTOM - top:
        room = int((_BOTTOM - top) / (size * _LINE))
        lines = [*lines[: room - 1], _shorten(lines[room - 1], font, width)]
    middle = top + len(lines) * size * _LINE / 2
    _draw_lines(draw, lines, font, _LEFT, middle, look.message)


def _draw_list(
    draw: ImageDraw.ImageDraw, rows: list[tuple[str, str]], top: int, look: Look
) -> None:
    """Draw names on the left and values on the right."""
    tall = _BOTTOM - top
    if len(rows) * _SMALLEST_ROWS * _ROW > tall and _draw_two_columns(
        draw, rows, top, look
    ):
        return
    for size in range(_LARGEST, _SMALLEST - 1, -2):
        if len(rows) * size * _ROW <= tall:
            break
    room = int(tall / (size * _ROW))
    left_out = 0
    if len(rows) > room:
        left_out = len(rows) - room + 1
        rows = rows[: room - 1]
    font = _font(_MEDIUM, size)
    step = min(tall / (len(rows) + bool(left_out)), size * 1.8)
    middle = top + step / 2
    for name, value in rows:
        wide = round(font.getlength(value))
        if font.getlength(name) > _RIGHT - _LEFT - wide - 40:
            name = _shorten(name, font, _RIGHT - _LEFT - wide - 40)
        _draw_lines(draw, [name], font, _LEFT, middle, look.title)
        _draw_lines(draw, [value], font, _RIGHT - wide, middle, look.message)
        middle += step
    if left_out:
        _draw_lines(draw, [f"+{left_out}"], font, _LEFT, middle, look.time)


def _draw_two_columns(
    draw: ImageDraw.ImageDraw, rows: list[tuple[str, str]], top: int, look: Look
) -> bool:
    """Draw a long list in two columns, or return False if its names do not fit."""
    tall = _BOTTOM - top
    width = (_RIGHT - _LEFT - 72) // 2
    down = min(-(-len(rows) // 2), int(tall / (_SMALLEST * _ROW)))
    for size in range(min(_LARGEST, int(tall / down / _ROW)), _SMALLEST - 1, -1):
        font = _font(_MEDIUM, size)
        spare = [
            width - 28 - font.getlength(value) - font.getlength(name)
            for name, value in rows
        ]
        if min(spare) >= 0:
            break
    # One column has more space for each name.
    if any(
        font.getlength(name) + left < min(font.getlength(name), _SHORTEST_NAME)
        for left, (name, _) in zip(spare, rows, strict=True)
    ):
        return False
    left_out = 0
    if len(rows) > down * 2:
        left_out = len(rows) - down * 2 + 1
        rows = rows[: down * 2 - 1]
    step = min(tall / down, size * 1.8)
    for index, (name, value) in enumerate(rows):
        left = _LEFT + index // down * (width + 72)
        middle = top + (index % down + 0.5) * step
        wide = round(font.getlength(value))
        if font.getlength(name) > width - wide - 28:
            name = _shorten(name, font, width - wide - 28)
        _draw_lines(draw, [name], font, left, middle, look.title)
        _draw_lines(draw, [value], font, left + width - wide, middle, look.message)
    if left_out:
        left, middle = _LEFT + width + 72, top + (down - 0.5) * step
        _draw_lines(draw, [f"+{left_out}"], font, left, middle, look.time)
    return True


def _camera_page(
    alert: Alert, look: Look, picture: bytes, small: bool = False
) -> Image.Image:
    """Draw the camera picture over the whole page, with the words at the top.

    With `small`, the words are large enough to read in the notification itself.
    """
    image = Image.new("RGB", (WIDTH, HEIGHT))
    with Image.open(BytesIO(picture)) as photo:
        photo = photo.convert("RGB")
        if photo.width / photo.height >= 1.5:
            photo = ImageOps.fit(photo, image.size)
        else:  # Cutting a tall picture to fit could cut off what it is about.
            photo = ImageOps.contain(photo, image.size)
        image.paste(
            photo, ((WIDTH - photo.width) // 2, (HEIGHT - photo.height) // 2)
        )
    tile, heading, body, most = (168, 84, 72, 2) if small else (104, 56, 40, 6)
    title = clean(alert.title or "").replace("\n", " ")
    words = [clean(alert.message), clean(alert.details or "", _MAX_CHARS)]
    text = "\n".join(part for part in words if part) or look.fallback
    if not title and _fits(text, body, 700):
        title, text = text, ""
    left = _LEFT + tile + 28
    medium = _font(_MEDIUM, body)
    beside = round(medium.getlength(alert.time)) + 32 if alert.time else 0
    lines = _first_lines(text, medium, _RIGHT - left - (0 if title else beside), most)
    # The words start level with the top of the icon.
    head = round(heading * _LINE) if title else 0
    block = head + len(lines) * body * _LINE
    top = _TOP + max(0, (tile - block) / 2)
    end = max(_TOP + tile, top + block)  # Even behind the words, then fading out.
    shade = Image.new("L", (1, HEIGHT))
    for y in range(HEIGHT):
        shade.putpixel((0, y), max(0, int(170 * min(1, 1 - (y - end) / 140))))
    image.paste((0, 0, 0), (0, 0), shade.resize(image.size))
    draw = ImageDraw.Draw(image)
    _paste_icon(image, alert, _LEFT, _TOP, tile, look)
    first = top + (head or body * _LINE) / 2
    if alert.time:
        _draw_lines(draw, [alert.time], medium, _RIGHT - beside + 32, first, _LIGHT)
    if title:
        line, font = _one_line(title, _SEMIBOLD, heading, _RIGHT - left - beside)
        _draw_lines(draw, [line], font, left, first, _WHITE)
    if lines:
        middle = top + head + len(lines) * body * _LINE / 2
        _draw_lines(draw, lines, medium, left, middle, _LIGHT)
    return image
