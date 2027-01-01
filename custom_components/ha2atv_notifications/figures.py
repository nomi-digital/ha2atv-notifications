"""Draws a list of values as a ring, as bars or as tiles."""

from math import cos, radians, sin
import re

from PIL import Image, ImageDraw

from .alert_queue import Alert
from .render import (
    _CAPITALS,
    _MEDIUM,
    _SEMIBOLD,
    TILE_COLORS,
    Color,
    Look,
    _font,
    _rounded,
    _shorten,
)

type Box = tuple[int, int, int, int]
type Rows = list[tuple[str, str]]

MOST = 6  # Values that are easy to read at a glance.
_MOST_BESIDE = 6  # Next to a ring.
_MOST_ROWS = 3  # Next to a ring, each on a line of its own.
_NAME = 32
_SMALLEST = 44  # The smallest size of a value.
_SMALLEST_BAR = 28  # The smallest size of the words beside a bar.
_SHORTEST_BAR = 300
_UNIT = 0.55  # The size of a unit, for a value of size 1.
_LONGEST_UNIT = 8
_SMALLEST_RING, _LARGEST_RING = 240, 340
_GAP = 20
_APART = 44  # Between columns beside a ring.
_UNDER = 26  # Between a name and its value.
_CAPITAL = 0.73  # The height of a capital, for a font size of 1.
# A number may have spaces between its thousands, and a unit may have a digit: m/s2.
_VALUE = re.compile(
    r"(\D*\d(?:[\d.,:]|\s(?=\d{3}(?!\d)))*)(?:\s+|(?=[%°]))(\D+|[^\s\d]\S*)"
)
_PERCENTAGE = re.compile(r"(\d{1,3}(?:[.,]\d+)?)\s?%")
# A low battery is red or orange. For other percentages, low can be good.
_BATTERY = re.compile("batter|akku|bater|accu(?!r)", re.IGNORECASE)
_ONLY_BATTERY = re.compile(
    r"((nivel|niveau) de (la )?)?(batter|akku|bater|accu(?!r))\w*( level)?",
    re.IGNORECASE,
)


def draw_figures(
    image: Image.Image, alert: Alert, rows: Rows, box: Box, look: Look
) -> bool:
    """Draw the values in `box`, or return False if a plain list suits them better."""
    rows = [(name, _rounded_off(value)) for name, value in rows]
    percentages = [percentage(value) for _, value in rows]
    known = [index for index, part in enumerate(percentages) if part is not None]
    if len(known) == len(rows):
        return _draw_bars(image, alert, rows, box, look)
    if len(known) == 1 and _draw_ring(image, alert, rows, known[0], box, look):
        return True
    return _draw_tiles(image, rows, box, look)


def percentage(value: str) -> float | None:
    """Return the number in a value such as "80%", or None."""
    if not (match := _PERCENTAGE.fullmatch(value)):
        return None
    number = float(match[1].replace(",", "."))
    return number if number <= 100 else None


def _rounded_off(value: str) -> str:
    """Return "33.3%" for a percentage such as "33.333333%"."""
    match = re.fullmatch(r"(\d+[.,]\d)(\d+)(\s?%)", value)
    if not match:
        return value
    comma = "," in match[1]
    number = f"{float((match[1] + match[2]).replace(',', '.')):.1f}"
    return (number.replace(".", ",") if comma else number) + match[3]


def split_unit(value: str) -> tuple[str, str]:
    """Return a value such as "248 mi" as its number and its unit."""
    match = _VALUE.fullmatch(value)
    if match and len(match[2]) <= _LONGEST_UNIT:
        return match[1], match[2]
    return value, ""


def _mix(look: Look, part: float) -> Color:
    """Return the background with a little of the color of the words in it."""
    red, green, blue = (
        round(under + (over - under) * part)
        for under, over in zip(look.background, look.title, strict=True)
    )
    return red, green, blue


def _of_battery(text: str) -> bool:
    return bool(_BATTERY.search(text))


def _color(alert: Alert, rows: Rows, name: str, part: float, look: Look) -> Color:
    # The icon says that all are batteries, unless one is simply called "Battery".
    apart = any(_ONLY_BATTERY.fullmatch(one.strip()) for one, _ in rows)
    if _of_battery(name) or (not apart and _of_battery(alert.icon or "")):
        if part < 20:
            return TILE_COLORS["red" if part < 10 else "orange"]
        return TILE_COLORS["green"]
    return TILE_COLORS[alert.color or look.icon_color]


def _panel(image: Image.Image, box: Box, radius: int, fill: Color) -> None:
    size = (box[2] - box[0], box[3] - box[1])
    image.paste(fill, box, _rounded(size, radius))


def _name(
    image: Image.Image, text: str, left: float, middle: float, look: Look
) -> None:
    baseline = middle + _NAME * _CAPITALS
    ImageDraw.Draw(image).text(
        (left, baseline), text, font=_font(_MEDIUM, _NAME), fill=look.time, anchor="ls"
    )


def _spaced(value: str, size: int) -> tuple[str, str, float, float]:
    """Return a value in two parts, where its unit starts and how wide it all is."""
    number, unit = split_unit(value)
    after = _font(_SEMIBOLD, size).getlength(number)
    if not unit:
        return number, unit, after, after
    after += size * (0.05 if unit[0] in "%°" else 0.17)
    wide = after + _font(_MEDIUM, round(size * _UNIT)).getlength(unit)
    return number, unit, after, wide


def _draw_value(
    image: Image.Image, value: str, left: float, baseline: float, size: int, look: Look
) -> None:
    draw = ImageDraw.Draw(image)
    number, unit, after, _ = _spaced(value, size)
    font = _font(_SEMIBOLD, size)
    draw.text((left, baseline), number, font=font, fill=look.title, anchor="ls")
    if unit:
        font = _font(_MEDIUM, round(size * _UNIT))
        spot = (left + after, baseline)
        draw.text(spot, unit, font=font, fill=look.time, anchor="ls")


def _size(rows: Rows, largest: int, width: float) -> int | None:
    """Return the size at which every value fits, or None if a name or value cannot."""
    font = _font(_MEDIUM, _NAME)
    if any(font.getlength(name) > width for name, _ in rows):
        return None
    for size in range(largest, _SMALLEST - 1, -2):
        if all(_spaced(value, size)[3] <= width for _, value in rows):
            return size
    return None


def _draw_tiles(image: Image.Image, rows: Rows, box: Box, look: Look) -> bool:
    if len(rows) > MOST:
        return False
    if len(rows) == 3 and _draw_first_large(image, rows, box, look):
        return True
    left, top, right, bottom = box
    across = 2 if len(rows) in (2, 4) else 3
    lines = [rows[at : at + across] for at in range(0, len(rows), across)]
    tall = min(170, (bottom - top - _GAP * (len(lines) - 1)) // len(lines))
    width = (right - left - _GAP * (across - 1)) // across
    if not (size := _size(rows, min(72, round((tall - 104) / 0.73)), width - 56)):
        return False
    for line in lines:
        wide = (right - left - _GAP * (len(line) - 1)) // len(line)
        for index, (name, value) in enumerate(line):
            start = left + index * (wide + _GAP)
            _panel(image, (start, top, start + wide, top + tall), 28, _mix(look, 0.07))
            _name(image, name, start + 28, top + 44, look)
            _draw_value(image, value, start + 28, top + tall - 30, size, look)
        top += tall + _GAP
    return True


def _draw_first_large(image: Image.Image, rows: Rows, box: Box, look: Look) -> bool:
    """Draw the first of three values large, with the other two beside it."""
    left, top, right, bottom = box
    wide = round((right - left - _GAP) * 0.58)
    tall = (bottom - top - _GAP) // 2
    beside = left + wide + _GAP
    first = _size(rows[:1], min(150, round((bottom - top) * 0.44)), wide - 72)
    most = min(76, round((tall - 88) / _CAPITAL))
    size = _size(rows[1:], most, right - beside - 56)
    if not first or not size or first < size:
        return False
    fill = _mix(look, 0.07)
    _panel(image, (left, top, left + wide, bottom), 28, fill)
    _name(image, rows[0][0], left + 36, top + 52, look)
    # In the middle of the space under its name.
    baseline = (top + 76 + bottom) / 2 + first * _CAPITALS - 12
    _draw_value(image, rows[0][1], left + 36, baseline, first, look)
    for index, (name, value) in enumerate(rows[1:]):
        above = top + index * (tall + _GAP)
        _panel(image, (beside, above, right, above + tall), 28, fill)
        _name(image, name, beside + 28, above + 44, look)
        _draw_value(image, value, beside + 28, above + tall - 32, size, look)
    return True


def _draw_bars(
    image: Image.Image, alert: Alert, rows: Rows, box: Box, look: Look
) -> bool:
    left, top, right, bottom = box
    step = min(88, (bottom - top) / len(rows))
    size = min(44, int(step * 0.72))
    if size < _SMALLEST_BAR:
        return False
    # Long names get smaller first, and are cut only if that is not enough.
    for size in range(size, min(size, _NAME) - 1, -2):
        names = _font(_MEDIUM, size)
        values = _font(_SEMIBOLD, size)
        start = left + round(max(names.getlength(name) for name, _ in rows)) + 40
        end = right - round(max(values.getlength(value) for _, value in rows)) - 40
        if end - start >= _SHORTEST_BAR:
            break
    else:
        start = end - _SHORTEST_BAR
        room = start - left - 40
        rows = [
            (
                name if names.getlength(name) <= room else _shorten(name, names, room),
                value,
            )
            for name, value in rows
        ]
    start = max(start, min(left + 400, end - 360))
    draw = ImageDraw.Draw(image)
    middle = top + step / 2
    thick = min(26, round(step / 4) * 2)
    for name, value in rows:
        baseline = middle + size * _CAPITALS
        draw.text((left, baseline), name, font=names, fill=look.title, anchor="ls")
        draw.text((right, baseline), value, font=values, fill=look.title, anchor="rs")
        above = round(middle) - thick // 2
        track = (start, above, end, above + thick)
        _panel(image, track, thick // 2, _mix(look, 0.18))
        if part := percentage(value):
            until = start + max(thick, round((end - start) * part / 100))
            color = _color(alert, rows, name, part, look)
            filled = (start, above, until, above + thick)
            _panel(image, filled, thick // 2, color)
        middle += step
    return True


def _draw_ring(
    image: Image.Image, alert: Alert, rows: Rows, index: int, box: Box, look: Look
) -> bool:
    """Draw a percentage as a ring, with the other values beside it."""
    left, top, right, bottom = box
    name, value = rows[index]
    others = rows[:index] + rows[index + 1 :]
    across = min(_LARGEST_RING, bottom - top)
    if across < _SMALLEST_RING or len(others) > _MOST_BESIDE:
        return False
    for small in range(36, 25, -2):
        if (font := _font(_MEDIUM, small)).getlength(name) <= across * 0.64:
            break
    else:
        return False
    start = left + across + 72
    beside = _rows_size(others, right - start) if len(others) <= _MOST_ROWS else None
    # Two rows leave space around each value, so three columns come before three rows.
    for columns in (1,) if len(others) <= _MOST_ROWS else (2, 3) if len(others) == 4 else (3, 2):
        lines = -(-len(others) // columns)
        step = min(150, across / lines)
        room = (right - start - _APART * (columns - 1)) / columns
        largest = min(64, round((step - _NAME * _CAPITAL - _UNDER - 40) / _CAPITAL))
        if beside or (size := _size(others, largest, room)):
            break
    else:
        return False
    part = percentage(value) or 0
    _paste_ring(image, (left, top), across, 1, _mix(look, 0.18))
    if part:
        color = _color(alert, rows, name, part, look)
        _paste_ring(image, (left, top), across, part / 100, color)
    center, middle = left + across / 2, top + across / 2
    large = round(across * 0.32)
    while (wide := _spaced(value, large)[3]) > across * 0.7:
        large -= 2
    _draw_value(image, value, center - wide / 2, middle + large * 0.27, large, look)
    ImageDraw.Draw(image).text(
        (center, middle + across * 0.25), name, font=font, fill=look.time, anchor="ms"
    )
    if beside:
        _draw_rows(image, others, (start, top, right, top + across), beside, look)
        return True
    first = middle - lines * step / 2
    for at, (name, value) in enumerate(others):
        spot = start + at % columns * (room + _APART)
        above = first + at // columns * step
        # The name and its value, together in the middle of their row.
        block = _NAME * _CAPITAL + _UNDER + size * _CAPITAL
        above += (step - block) / 2
        _name(image, name, spot, above + _NAME * _CAPITALS, look)
        _draw_value(image, value, spot, above + block, size, look)
    return True


def _rows_size(
    rows: Rows, width: float, largest: int = 68, smallest: int = _SMALLEST
) -> tuple[int, int] | None:
    """Return the sizes at which each name fits on one line with its value."""
    for size in range(largest, smallest - 1, -2):
        names = _font(_MEDIUM, small := round(size * 0.65))
        if all(
            names.getlength(name) + 40 + _spaced(value, size)[3] <= width
            for name, value in rows
        ):
            return small, size
    return None


def _draw_rows(
    image: Image.Image, rows: Rows, box: Box, sizes: tuple[int, int], look: Look
) -> None:
    """Draw names on the left and large values on the right, with lines between."""
    left, top, right, bottom = box
    draw = ImageDraw.Draw(image)
    step = min(130, (bottom - top) / len(rows))
    above = (top + bottom - step * len(rows)) / 2
    small, size = sizes
    for index, (name, value) in enumerate(rows):
        if index:
            draw.rectangle((left, round(above), right, round(above) + 1), fill=look.line)
        baseline = above + step / 2 + size * _CAPITALS
        font = _font(_MEDIUM, small)
        draw.text((left, baseline), name, font=font, fill=look.time, anchor="ls")
        _draw_value(image, value, right - _spaced(value, size)[3], baseline, size, look)
        above += step


def _paste_ring(
    image: Image.Image, spot: tuple[int, int], across: int, part: float, color: Color
) -> None:
    """Draw part of a ring from the top, with round ends."""
    big = across * 4
    thick = round(big * 0.09)
    mask = Image.new("L", (big, big))
    draw = ImageDraw.Draw(mask)
    end = 360 * part - 90
    draw.arc((0, 0, big - 1, big - 1), -90, end, fill=255, width=thick)
    if part < 1:
        middle, half = big / 2, thick / 2
        for angle in (-90, end):
            x = middle + (middle - half) * cos(radians(angle))
            y = middle + (middle - half) * sin(radians(angle))
            draw.ellipse((x - half, y - half, x + half, y + half), fill=255)
    image.paste(color, spot, mask.resize((across, across), Image.Resampling.LANCZOS))
