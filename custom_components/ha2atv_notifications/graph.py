"""Draws how a sensor changed, with other values beside it."""

from dataclasses import dataclass

from PIL import Image, ImageChops, ImageDraw

from .alert_queue import Alert
from .figures import (
    _NAME,
    Box,
    Rows,
    _draw_rows,
    _mix,
    _name,
    _rows_size,
)
from .render import _CAPITALS, _MEDIUM, TILE_COLORS, Color, Look, _font, _shorten
from .sheet import Sheet

_STEPS = 160  # Points along the line. More would not show from a sofa.
_WIDE = 660  # Of the graph, with values beside it.
_APART = 48
_MOST_BESIDE = 5
_LEAST_TALL = 220
_INSIDE = 28
_FINE = 3  # Drawn this much larger, then made smaller for smooth lines.
_LINE_WIDE = 5


@dataclass(frozen=True, slots=True)
class Graph:
    """What a sensor did in a period. Each point is a time and a value from then on."""

    name: str
    unit: str
    points: tuple[tuple[float, float], ...]
    start: float
    end: float
    start_label: str
    end_label: str
    peak: str = "{value}"  # Words around the highest value.
    comma: bool = False  # Whether decimals have a comma.


def steps(graph: Graph, count: int = _STEPS) -> list[float | None]:
    """Return the average in equal parts of the period, or None before the first value."""
    wide = (graph.end - graph.start) / count
    if wide <= 0 or not graph.points:
        return []
    points = sorted(graph.points)
    ends = [*(at for at, _ in points[1:]), float("inf")]
    sums, times = [0.0] * count, [0.0] * count
    for (at, value), until in zip(points, ends, strict=True):
        since, until = max(at, graph.start), min(until, graph.end)
        part = int((since - graph.start) / wide)
        while since < until and part < count:
            edge = min(until, graph.start + (part + 1) * wide)
            if edge > since:
                sums[part] += value * (edge - since)
                times[part] += edge - since
                since = edge
            part += 1
    return [total / time if time else None for total, time in zip(sums, times, strict=True)]


def _number(value: float, comma: bool) -> str:
    text = f"{value:.0f}" if abs(value) >= 100 else f"{value:.1f}".removesuffix(".0")
    text = "0" if text == "-0" else text
    return text.replace(".", ",") if comma else text


def _with_unit(value: str, unit: str) -> str:
    return f"{value} {unit}".strip()


def labels(graph: Graph) -> tuple[str, float, float]:
    """Return the words for the highest value, and the values at the bottom and the top."""
    shown = [value for at, value in graph.points if at <= graph.end]
    low, high = min(shown), max(shown)
    unit, by = graph.unit, 1.0
    if unit in ("W", "Wh") and high >= 1000:
        unit, by = f"k{unit}", 1000.0
    most = _number(high / by, graph.comma)
    if low >= 0 and low <= high / 2:
        return graph.peak.format(value=_with_unit(most, unit)), 0.0, high
    # A temperature would be a flat line if the graph started at zero.
    least = _number(low / by, graph.comma)
    words = _with_unit(most if least == most else f"{least} – {most}", unit)
    space = (high - low) * 0.1 or 1.0
    return words, low - space, high


def draw_graph(
    image: Sheet, alert: Alert, graph: Graph, rows: Rows, box: Box, look: Look
) -> bool:
    """Draw the graph with `rows` beside it, or return False if they do not fit."""
    left, top, right, bottom = box
    parts = steps(graph)
    if sum(part is not None for part in parts) < 2 or bottom - top < _LEAST_TALL:
        return False
    end = left + _WIDE if rows else right
    if rows:
        if len(rows) > _MOST_BESIDE:
            return False
        beside = (end + _APART, top, right, bottom)
        largest = int((bottom - top) / len(rows) * 0.68)
        if not (sizes := _rows_size(rows, right - end - _APART, min(68, largest), 36)):
            return False
        _draw_rows(image, rows, beside, sizes, look)
    image.panel((left, top, end, bottom), 28, _mix(look, 0.07))
    words, low, high = labels(graph)
    font = _font(_MEDIUM, _NAME)
    middle = top + 44
    baseline = middle + _NAME * _CAPITALS
    image.text((end - _INSIDE, baseline), words, font=font, fill=look.time, anchor="rs")
    room = end - left - 2 * _INSIDE - round(font.getlength(words)) - 32
    name = graph.name.replace("\n", " ")
    if font.getlength(name) > room:
        name = _shorten(name, font, room)
    _name(image, name, left + _INSIDE, middle, look)
    color = TILE_COLORS[alert.color or look.icon_color]
    area = (left + _INSIDE, top + 88, end - _INSIDE, bottom - 66)
    _draw_line(image, parts, low, high, area, color)
    image.rectangle((area[0], area[3], area[2], area[3] + 1), fill=look.line)
    for spot, label, anchor in (
        (area[0], graph.start_label, "ls"),
        (area[2], graph.end_label, "rs"),
    ):
        image.text((spot, bottom - 24), label, font=font, fill=look.time, anchor=anchor)
    return True


def _draw_line(
    image: Sheet,
    parts: list[float | None],
    low: float,
    high: float,
    area: Box,
    color: Color,
) -> None:
    """Draw the line, and the space under it in the same color fading out."""
    left, top, right, bottom = (image.pixels(edge) for edge in area)
    wide, tall = (right - left) * _FINE, (bottom - top) * _FINE
    edge = image.pixels(_LINE_WIDE * _FINE)
    scale = (tall - 2 * edge) / ((high - low) or 1)
    line = [
        (index / (len(parts) - 1) * wide, tall - edge / 2 - (part - low) * scale)
        for index, part in enumerate(parts)
        if part is not None
    ]
    under = Image.new("L", (wide, tall))
    ImageDraw.Draw(under).polygon(
        [(line[0][0], tall), *line, (line[-1][0], tall)], fill=255
    )
    fade = Image.linear_gradient("L").transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    fade = fade.resize((wide, tall)).point(lambda value: round(25 + value * 0.38))
    mask = ImageChops.multiply(under, fade)
    ImageDraw.Draw(mask).line(line, fill=255, width=edge, joint="curve")
    size = (right - left, bottom - top)
    image.image.paste(color, (left, top), mask.resize(size, Image.Resampling.LANCZOS))
