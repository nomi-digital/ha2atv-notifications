"""Draws emoji from Google's Noto Color Emoji, as the drawing library cannot.

The font keeps each emoji as shapes with a color or a gradient (COLR version 1). This
reads only what that font uses of it.
"""

from functools import lru_cache
import logging
import math
from pathlib import Path
import re
import struct

from PIL import Image, ImageChops, ImageDraw, ImageFont, features

_LOGGER = logging.getLogger(__name__)
_FONTS = Path(__file__).parent / "fonts"
_FINE = 3  # Drawn this much larger, then made smaller for smooth edges.
_LARGEST = 220  # No icon is larger.
_STEPS = 96  # Of color in a gradient.
_FLAG_SIZE = 109  # The only size the flags come in.
PREFIX = "emoji:"

# Every character that may start an emoji, without those common in plain text.
_BASE = (
    "\u203c\u2049\u2194-\u2199\u21a9\u21aa\u231a\u231b\u2328\u23cf\u23e9-\u23f3"
    "\u23f8-\u23fa\u24c2\u25aa\u25ab\u25b6\u25c0\u25fb-\u25fe\u2600-\u2604\u260e"
    "\u2611\u2614\u2615\u2618\u261d\u2620\u2622\u2623\u2626\u262a\u262e\u262f"
    "\u2638-\u263a\u2640\u2642\u2648-\u2653\u265f\u2660\u2663\u2665\u2666\u2668"
    "\u267b\u267e\u267f\u2692-\u2697\u2699\u269b\u269c\u26a0\u26a1\u26a7\u26aa"
    "\u26ab\u26b0\u26b1\u26bd\u26be\u26c4\u26c5\u26c8\u26ce\u26cf\u26d1\u26d3\u26d4"
    "\u26e9\u26ea\u26f0-\u26f5\u26f7-\u26fa\u26fd\u2702\u2705\u2708-\u270d\u270f"
    "\u2712\u2714\u2716\u271d\u2721\u2728\u2733\u2734\u2744\u2747\u274c\u274e"
    "\u2753-\u2755\u2757\u2763\u2764\u2795-\u2797\u27a1\u27b0\u27bf\u2934\u2935"
    "\u2b05-\u2b07\u2b1b\u2b1c\u2b50\u2b55\u3030\u303d\u3297\u3299\U0001f004"
    "\U0001f0cf\U0001f170\U0001f171\U0001f17e\U0001f17f\U0001f18e"
    "\U0001f191-\U0001f19a\U0001f201\U0001f202\U0001f21a\U0001f22f"
    "\U0001f232-\U0001f23a\U0001f250\U0001f251\U0001f300-\U0001f321"
    "\U0001f324-\U0001f393\U0001f396\U0001f397\U0001f399-\U0001f39b"
    "\U0001f39e-\U0001f3f0\U0001f3f3-\U0001f3f5\U0001f3f7-\U0001f3fa"
    "\U0001f400-\U0001f4fd\U0001f4ff-\U0001f53d\U0001f549-\U0001f54e"
    "\U0001f550-\U0001f567\U0001f56f\U0001f570\U0001f573-\U0001f57a\U0001f587"
    "\U0001f58a-\U0001f58d\U0001f590\U0001f595\U0001f596\U0001f5a4\U0001f5a5"
    "\U0001f5a8\U0001f5b1\U0001f5b2\U0001f5bc\U0001f5c2-\U0001f5c4"
    "\U0001f5d1-\U0001f5d3\U0001f5dc-\U0001f5de\U0001f5e1\U0001f5e3\U0001f5e8"
    "\U0001f5ef\U0001f5f3\U0001f5fa-\U0001f64f\U0001f680-\U0001f6c5"
    "\U0001f6cb-\U0001f6d2\U0001f6d5-\U0001f6d8\U0001f6dc-\U0001f6e5\U0001f6e9"
    "\U0001f6eb\U0001f6ec\U0001f6f0\U0001f6f3-\U0001f6fc\U0001f7e0-\U0001f7eb"
    "\U0001f7f0\U0001f90c-\U0001f93a\U0001f93c-\U0001f945\U0001f947-\U0001f9ff"
    "\U0001fa70-\U0001fa7c\U0001fa80-\U0001fa8a\U0001fa8e-\U0001fac6\U0001fac8"
    "\U0001facd-\U0001fadc\U0001fadf-\U0001faea\U0001faef-\U0001faf8"
)
_TONES = "\U0001f3fb-\U0001f3ff"
_LETTERS = "\U0001f1e6-\U0001f1ff"  # Two of these make a flag.
_ONE = f"[{_BASE}](?:\ufe0f|[{_TONES}])?[\U000e0020-\U000e007f]*"
_EMOJI = re.compile(
    rf"\s*((?:{_ONE}(?:\u200d{_ONE})*|[{_LETTERS}]{{2}}|[0-9#*]\ufe0f?\u20e3))\ufe0f?\s*"
)

type Color = tuple[int, int, int, int]
type Point = tuple[float, float]
type Matrix = tuple[float, float, float, float, float, float]
type Stops = list[tuple[float, Color]]


def split_emoji(text: str) -> tuple[str | None, str]:
    """Return the emoji that a text starts with, if any, and the rest of the text."""
    found = _EMOJI.match(text)
    return (found.group(1), text[found.end() :]) if found else (None, text)


def _times(a: Matrix, b: Matrix) -> Matrix:
    """Return the matrix that does `b` first and then `a`."""
    return (
        a[0] * b[0] + a[2] * b[1],
        a[1] * b[0] + a[3] * b[1],
        a[0] * b[2] + a[2] * b[3],
        a[1] * b[2] + a[3] * b[3],
        a[0] * b[4] + a[2] * b[5] + a[4],
        a[1] * b[4] + a[3] * b[5] + a[5],
    )


def _at(matrix: Matrix, point: Point) -> Point:
    a, b, c, d, e, f = matrix
    return a * point[0] + c * point[1] + e, b * point[0] + d * point[1] + f


def _color_at(stops: Stops, at: float) -> Color:
    if at <= stops[0][0]:
        return stops[0][1]
    for (low, one), (high, two) in zip(stops, stops[1:], strict=False):
        if at <= high:
            part = (at - low) / (high - low) if high > low else 1
            mixed = (round(a + (b - a) * part) for a, b in zip(one, two, strict=True))
            return tuple(mixed)  # type: ignore[return-value]
    return stops[-1][1]


class _Font:
    """Reads the emoji of one font file."""

    def __init__(self, path: Path) -> None:
        self._data = path.read_bytes()
        self._tables = {
            tag: start
            for tag, _, start, _ in (
                self._read("4sIII", 12 + index * 16)
                for index in range(self._read("H", 4)[0])
            )
        }
        self.em = self._read("H", self._tables[b"head"] + 18)[0]
        self._characters = self._read_characters()
        self._joined = self._read_joined()
        colr = self._tables[b"COLR"]
        glyphs, self._layers = (colr + at for at in self._read("II", colr + 14))
        self._paints = {
            glyph: glyphs + at
            for glyph, at in (
                self._read("HI", glyphs + 4 + index * 6)
                for index in range(self._read("I", glyphs)[0])
            )
        }
        cpal = self._tables[b"CPAL"]
        self._colors = cpal + self._read("I", cpal + 8)[0]

    def _read(self, kinds: str, at: int) -> tuple:
        return struct.unpack_from(f">{kinds}", self._data, at)

    def _offset(self, at: int) -> int:
        return int.from_bytes(self._data[at : at + 3], "big")

    def _read_characters(self) -> dict[int, int]:
        """Return the glyph of each character."""
        cmap = self._tables[b"cmap"]
        for index in range(self._read("H", cmap + 2)[0]):
            start = cmap + self._read("I", cmap + 8 + index * 8)[0]
            if self._read("H", start)[0] == 12:
                break
        else:
            raise ValueError("No characters in the font")
        return {
            first + more: glyph + more
            for first, last, glyph in (
                self._read("III", start + 16 + index * 12)
                for index in range(self._read("I", start + 12)[0])
            )
            for more in range(last - first + 1)
        }

    def _covered(self, at: int) -> list[int]:
        """Return the glyphs in a coverage table."""
        kind, count = self._read("HH", at)
        if kind == 1:
            return list(self._read(f"{count}H", at + 4))
        return [
            glyph
            for index in range(count)
            for first, last in [self._read("HH", at + 4 + index * 6)]
            for glyph in range(first, last + 1)
        ]

    def _read_joined(self) -> list[dict[tuple[int, ...], int]]:
        """Return, for each step, which glyphs become one glyph."""
        gsub = self._tables[b"GSUB"]
        lookups = gsub + self._read("H", gsub + 8)[0]
        steps = []
        for index in range(self._read("H", lookups)[0]):
            lookup = lookups + self._read("H", lookups + 2 + index * 2)[0]
            kind, _, count = self._read("HHH", lookup)
            if kind != 4:
                continue
            step: dict[tuple[int, ...], int] = {}
            for table in range(count):
                start = lookup + self._read("H", lookup + 6 + table * 2)[0]
                firsts = self._covered(start + self._read("H", start + 2)[0])
                for which, first in enumerate(firsts):
                    some = start + self._read("H", start + 6 + which * 2)[0]
                    for one in range(self._read("H", some)[0]):
                        at = some + self._read("H", some + 2 + one * 2)[0]
                        glyph, parts = self._read("HH", at)
                        rest = self._read(f"{parts - 1}H", at + 4)
                        step.setdefault((first, *rest), glyph)
            steps.append(step)
        return steps

    def glyph(self, emoji: str) -> int | None:
        """Return the glyph of an emoji, or None if the font does not have it."""
        glyphs = [self._characters.get(ord(one), 0) for one in emoji if one != "\ufe0f"]
        if not glyphs or 0 in glyphs:
            return None
        for step in self._joined:
            done: list[int] = []
            while glyphs:
                for length in range(len(glyphs), 1, -1):
                    if (joined := step.get(tuple(glyphs[:length]))) is not None:
                        done.append(joined)
                        del glyphs[:length]
                        break
                else:
                    done.append(glyphs.pop(0))
            glyphs = done
        return glyphs[0] if len(glyphs) == 1 and glyphs[0] in self._paints else None

    def draw(self, glyph: int, size: int) -> Image.Image:
        """Return the picture of a glyph, in a square with empty edges."""
        scale = size / (self.em * 1.5)
        # Letters have their y upward, from a line near the bottom.
        place = (scale, 0, 0, -scale, size * 0.08, size * 0.76)
        image = Image.new("RGBA", (size, size))
        self._paint(image, self._paints[glyph], place)
        return image

    def _paint(self, image: Image.Image, at: int, place: Matrix) -> None:
        """Draw a paint and everything in it."""
        kind = self._data[at]
        if kind == 1:
            count, first = self._read("BI", at + 1)
            for index in range(first, first + count):
                layer = self._read("I", self._layers + 4 + index * 4)[0]
                self._paint(image, self._layers + layer, place)
        elif kind == 10:
            outline = self._outline(self._read("H", at + 4)[0], place)
            if (mask := _mask(outline, image.size)) is not None:
                self._fill(image, at + self._offset(at + 1), place, *mask)
        elif kind == 11:
            self._paint(image, self._paints[self._read("H", at + 1)[0]], place)
        elif 12 <= kind <= 31:
            self._paint(
                image, at + self._offset(at + 1), _times(place, self._transform(at))
            )
        elif kind == 32:
            source, under = (Image.new("RGBA", image.size) for _ in range(2))
            self._paint(source, at + self._offset(at + 1), place)
            self._paint(under, at + self._offset(at + 5), place)
            image.alpha_composite(_combined(source, under, self._data[at + 4]))
        else:  # A color without a shape fills everything.
            whole = Image.new("L", image.size, 255)
            self._fill(image, at, place, whole, (0, 0))

    def _transform(self, at: int) -> Matrix:
        kind = self._data[at]
        if kind == 12:
            start = at + self._offset(at + 4)
            return tuple(part / 65536 for part in self._read("6i", start))  # type: ignore[return-value]
        if kind == 14:
            return (1, 0, 0, 1, *self._read("hh", at + 4))
        center: Point = (0, 0)
        if kind in (16, 18):
            x, y = (part / 16384 for part in self._read("hh", at + 4))
            if kind == 18:
                center = self._read("hh", at + 8)
            return (x, 0, 0, y, center[0] * (1 - x), center[1] * (1 - y))
        raise ValueError(f"Unknown transform {kind}")

    def _fill(
        self,
        image: Image.Image,
        at: int,
        place: Matrix,
        mask: Image.Image,
        corner: tuple[int, int],
    ) -> None:
        """Color the part of the picture that `mask` leaves open."""
        while 12 <= self._data[at] <= 31:
            place = _times(place, self._transform(at))
            at += self._offset(at + 1)
        place = (*place[:4], place[4] - corner[0], place[5] - corner[1])
        kind = self._data[at]
        if kind == 2:
            color = self._color(*self._read("Hh", at + 1))
            paint = Image.new("RGBA", mask.size, color)
        elif kind == 4:
            points = self._read("6h", at + 4)
            stops = self._stops(at + self._offset(at + 1))
            paint = _linear(mask.size, place, points, stops)
        elif kind == 6:
            circles = self._read("hhHhhH", at + 4)
            stops = self._stops(at + self._offset(at + 1))
            paint = _radial(mask.size, place, circles, stops)
        else:
            raise ValueError(f"Unknown paint {kind}")
        paint.putalpha(ImageChops.multiply(paint.getchannel("A"), mask))
        image.alpha_composite(paint, corner)

    def _color(self, index: int, alpha: int) -> Color:
        if index == 0xFFFF:  # The color of the text around it.
            return 0, 0, 0, round(255 * alpha / 16384)
        blue, green, red, its = self._data[
            self._colors_at(index) : self._colors_at(index) + 4
        ]
        return red, green, blue, round(its * alpha / 16384)

    def _colors_at(self, index: int) -> int:
        return self._colors + index * 4

    def _stops(self, at: int) -> Stops:
        return sorted(
            (
                (stop / 16384, self._color(index, alpha))
                for stop, index, alpha in (
                    self._read("hHh", at + 3 + which * 6)
                    for which in range(self._read("H", at + 1)[0])
                )
            ),
            key=lambda stop: stop[0],
        )

    def _outline(self, glyph: int, place: Matrix) -> list[list[Point]]:
        """Return the shapes of a glyph, as points close together."""
        start, end = self._read("II", self._tables[b"loca"] + glyph * 4)
        if start == end:
            return []
        at = self._tables[b"glyf"] + start
        count = self._read("h", at)[0]
        if count < 0:
            raise ValueError("A glyph made of others")
        ends = self._read(f"{count}H", at + 10)
        at += 10 + count * 2
        at += 2 + self._read("H", at)[0]  # Past the hints.
        flags: list[int] = []
        while len(flags) <= ends[-1]:
            flag = self._data[at]
            at += 1
            again = 1
            if flag & 8:
                again += self._data[at]
                at += 1
            flags += [flag] * again
        sides = []
        for short, same in ((2, 16), (4, 32)):
            value, values = 0, []
            for flag in flags:
                if flag & short:
                    value += self._data[at] if flag & same else -self._data[at]
                    at += 1
                elif not flag & same:
                    value += self._read("h", at)[0]
                    at += 2
                values.append(value)
            sides.append(values)
        points = [_at(place, point) for point in zip(*sides, strict=True)]
        shapes, first = [], 0
        for last in ends:
            on = [bool(flag & 1) for flag in flags[first : last + 1]]
            shapes.append(_smooth(points[first : last + 1], on))
            first = last + 1
        return shapes


def _smooth(points: list[Point], on: list[bool]) -> list[Point]:
    """Turn the curves of a shape into short straight lines."""
    full: list[tuple[Point, bool]] = []
    for index, (point, its) in enumerate(zip(points, on, strict=True)):
        before = points[index - 1]
        if not its and not on[index - 1]:  # Halfway between two that are off the line.
            full.append((((before[0] + point[0]) / 2, (before[1] + point[1]) / 2), True))
        full.append((point, its))
    start = next((index for index, (_, its) in enumerate(full) if its), 0)
    full = [*full[start:], *full[: start + 1]]
    out: list[Point] = []
    for index, (point, its) in enumerate(full):
        if its:
            out.append(point)
            continue
        (x0, y0), (x1, y1), (x2, y2) = full[index - 1][0], point, full[index + 1][0]
        steps = min(24, 2 + int((abs(x2 - x0) + abs(y2 - y0)) / 6))
        for step in range(1, steps):
            t = step / steps
            a, b, c = (1 - t) ** 2, 2 * t * (1 - t), t * t
            out.append((a * x0 + b * x1 + c * x2, a * y0 + b * y1 + c * y2))
    return out


def _mask(
    shapes: list[list[Point]], size: tuple[int, int]
) -> tuple[Image.Image, tuple[int, int]] | None:
    """Return what the shapes cover, and the corner where that starts."""
    shapes = [shape for shape in shapes if len(shape) > 2]
    if not shapes:
        return None
    across = [x for shape in shapes for x, _ in shape]
    down = [y for shape in shapes for _, y in shape]
    left, top = max(0, int(min(across))), max(0, int(min(down)))
    right = min(size[0], int(max(across)) + 2)
    bottom = min(size[1], int(max(down)) + 2)
    if right <= left or bottom <= top:
        return None
    box = (right - left, bottom - top)
    # A spot is filled unless as many shapes go one way round it as the other.
    ways = [Image.new("L", box), Image.new("L", box)]
    for shape in shapes:
        points = [(x - left, y - top) for x, y in shape]
        area = sum(
            a[0] * b[1] - b[0] * a[1]
            for a, b in zip(points, [*points[1:], points[0]], strict=True)
        )
        layer = Image.new("L", box)
        ImageDraw.Draw(layer).polygon(points, fill=1)
        way = int(area > 0)
        ways[way] = ImageChops.add(ways[way], layer)
    filled = ImageChops.difference(*ways)
    return filled.point(lambda value: 255 if value else 0), (left, top)


def _linear(
    size: tuple[int, int], place: Matrix, points: tuple[int, ...], stops: Stops
) -> Image.Image:
    """Return a gradient along a line."""
    (x0, y0), (x1, y1), (x2, y2) = (
        _at(place, points[index : index + 2]) for index in (0, 2, 4)
    )
    # The third point turns the gradient: colors run at a right angle to it.
    px, py = y2 - y0, x0 - x2
    long = math.hypot(px, py)
    along = ((x1 - x0) * px + (y1 - y0) * py) / long if long else 0
    if not along:
        return Image.new("RGBA", size, stops[-1][1])
    # How far along the gradient one step to the right and one down go.
    right, down = px / long / along, py / long / along
    begin = -(x0 * right + y0 * down)
    corners = [begin + x * right + y * down for x in (0, size[0]) for y in (0, size[1])]
    low, high = min(corners), max(corners)
    spread = (high - low) or 1
    ramp = Image.new("RGBA", (3, _STEPS * 4))
    tall = ramp.height
    draw = ImageDraw.Draw(ramp)
    for step in range(tall):
        at = low + spread * (step - 2) / (tall - 5)
        draw.line((0, step, 2, step), fill=_color_at(stops, at))
    by = (tall - 5) / spread
    return ramp.transform(
        size,
        Image.Transform.AFFINE,
        (0, 0, 1.5, right * by, down * by, (begin - low) * by + 2.5),
        Image.Resampling.BILINEAR,
    )


def _radial(
    size: tuple[int, int], place: Matrix, circles: tuple[int, ...], stops: Stops
) -> Image.Image:
    """Return a gradient from one circle to a larger one around it."""
    x0, y0, r0, x1, y1, r1 = circles
    if r0 > r1:
        x0, y0, r0, x1, y1, r1 = x1, y1, r1, x0, y0, r0
        stops = [(1 - at, color) for at, color in reversed(stops)]
    image = Image.new("RGBA", size, stops[-1][1])
    draw = ImageDraw.Draw(image)
    round_it = [
        (math.cos(angle), math.sin(angle))
        for angle in (step * math.tau / 72 for step in range(72))
    ]
    for step in range(_STEPS, -1, -1):
        part = step / _STEPS
        x, y = x0 + (x1 - x0) * part, y0 + (y1 - y0) * part
        radius = r0 + (r1 - r0) * part
        ring = [_at(place, (x + cos * radius, y + sin * radius)) for cos, sin in round_it]
        draw.polygon(ring, fill=_color_at(stops, max(0.0, part - 0.5 / _STEPS)))
    return image


def _combined(source: Image.Image, under: Image.Image, mode: int) -> Image.Image:
    """Return two pictures put together in one of the font's ways."""
    if mode == 5:  # The source, only where there is something under it.
        source.putalpha(
            ImageChops.multiply(source.getchannel("A"), under.getchannel("A"))
        )
        return source
    if mode == 20:
        mixed = ImageChops.soft_light(under.convert("RGB"), source.convert("RGB"))
        both = ImageChops.multiply(source.getchannel("A"), under.getchannel("A"))
        over = Image.merge("RGBA", (*mixed.split(), both))
        return Image.alpha_composite(Image.alpha_composite(under, _without(source, under)), over)
    raise ValueError(f"Unknown mode {mode}")


def _without(source: Image.Image, under: Image.Image) -> Image.Image:
    """Return the part of a picture that has nothing under it."""
    part = source.copy()
    empty = ImageChops.invert(under.getchannel("A"))
    part.putalpha(ImageChops.multiply(source.getchannel("A"), empty))
    return part


@lru_cache(maxsize=1)
def _font() -> _Font:
    return _Font(_FONTS / "NotoColorEmoji.ttf")


def _flag(emoji: str) -> Image.Image | None:
    if not features.check("raqm"):  # Without it, a flag would be two letters.
        return None
    font = ImageFont.truetype(_FONTS / "NotoColorEmojiFlags.ttf", _FLAG_SIZE)
    image = Image.new("RGBA", (_FLAG_SIZE * 4, _FLAG_SIZE * 2))
    ImageDraw.Draw(image).text((20, 20), emoji, font=font, embedded_color=True)
    box = image.getbbox()
    # One that is not in the font comes out as two boxes.
    return image.crop(box) if box and box[2] - box[0] < _FLAG_SIZE * 1.6 else None


def _versions(emoji: str) -> list[str]:
    """Return an emoji, and simpler ones to use if the font does not have it."""
    plain = re.sub(f"[{_TONES}]", "", emoji)
    return list(dict.fromkeys((emoji, plain, plain.split("\u200d")[0])))


@lru_cache(maxsize=32)
def emoji_picture(emoji: str, size: int) -> Image.Image | None:
    """Return an emoji that is `size` at its longest side, or None if it is unknown."""
    size = min(size, _LARGEST)
    try:
        if re.match(f"[{_LETTERS}]", emoji):
            image = _flag(emoji)
        else:
            font = _font()
            glyphs = (font.glyph(one) for one in _versions(emoji))
            glyph = next((one for one in glyphs if one is not None), None)
            image = None if glyph is None else font.draw(glyph, size * _FINE * 3 // 2)
    except (OSError, ValueError, LookupError, TypeError, struct.error):
        _LOGGER.warning("Could not draw an emoji", exc_info=True)
        return None
    if image is None or (box := image.getbbox()) is None:
        return None
    image = image.crop(box)
    scale = size / max(image.size)
    small = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    return image.resize(small, Image.Resampling.LANCZOS)
