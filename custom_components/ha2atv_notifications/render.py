"""Draws alerts as a picture, in the manner of an Apple notification."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import unicodedata

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .alert_queue import Alert
from .emoji import PREFIX, emoji_picture
from .mdi import icon_mask

WIDTH, HEIGHT = 1280, 720
MIN_HEIGHT = 400
# A long message makes the notification taller, up to this.
MAX_HEIGHT = 1100
# The smallest size that could be read from the couch in the TV test (line C).
MIN_SIZE = 72
MAX_ROWS = 4
# Far more than fits in the picture, so a very long message costs no extra time.
MAX_CHARS = 600

_HERE = Path(__file__).parent
_SEMIBOLD = str(_HERE / "fonts" / "InterDisplay-SemiBold.otf")
_MEDIUM = str(_HERE / "fonts" / "InterDisplay-Medium.otf")

type Color = tuple[int, int, int]


@dataclass(frozen=True, slots=True)
class Look:
    """The colors and largest sizes of the picture."""

    background: Color = (44, 44, 46)
    title: Color = (255, 255, 255)
    message: Color = (229, 229, 234)
    line: Color = (92, 92, 98)
    time: Color = (174, 174, 178)
    plain_size: int = 100
    title_size: int = 84
    message_size: int = 84
    row_size: int = 76
    icon_size: int = 168
    icon_color: str = "blue"
    fallback: str = "New notification"
    note: str = ""
    # Pixels for each point of the full-screen page.
    sharp: float = 1
    # What shows in place of an icon, by the key that an alert has for it.
    pictures: Mapping[str, Image.Image] = field(default_factory=dict)


TEXT_SIZES: dict[str, dict[str, int]] = {
    "standard": {},
    "large": {"plain_size": 128, "title_size": 104, "message_size": 104, "row_size": 88},
    "extra_large": {
        "plain_size": 152,
        "title_size": 124,
        "message_size": 124,
        "row_size": 100,
    },
}
ICON_SIZES: dict[str, dict[str, int]] = {
    "standard": {},
    "small": {"icon_size": 116},
    "none": {"icon_size": 0},
}
BACKGROUNDS: dict[str, dict[str, Color]] = {
    "dark": {},
    "black": {"background": (0, 0, 0), "line": (72, 72, 74)},
    "light": {
        "background": (242, 242, 247),
        "title": (0, 0, 0),
        "message": (44, 44, 46),
        "line": (190, 190, 196),
        "time": (99, 99, 102),
    },
}


def make_look(
    text_size: str = "standard",
    icon_size: str = "standard",
    icon_color: str = "blue",
    background: str = "dark",
    fallback: str = "New notification",
    note: str = "",
) -> Look:
    """Return the look for the chosen options."""
    return Look(
        **TEXT_SIZES[text_size],
        **ICON_SIZES[icon_size],
        **BACKGROUNDS[background],
        icon_color=icon_color,
        fallback=fallback,
        note=note,
    )


_WHITE = (255, 255, 255)
_BLUE = (27, 185, 243)
# Apart from HA2ATV's own blue, these are Apple's system colors.
TILE_COLORS: dict[str, Color] = {
    "blue": _BLUE,
    "green": (52, 199, 89),
    "orange": (255, 149, 0),
    "red": (255, 59, 48),
    "purple": (175, 82, 222),
    "gray": (142, 142, 147),
}
_MARGIN = 88  # In line with Apple's doorbell icon underneath.
_ART_NOTE, _ART = 400, 448  # A picture, with and without a note under it.
_PADDING = 64  # Below a single alert.
# In a list: the most height for each alert, by how many there are, and the space
# between the words of two, which is less if they would not fit otherwise.
_ROW_TALL = {2: 256, 3: 228, 4: 180}
_BETWEEN, _LEAST_BETWEEN = 80, 60
# Says which button of the remote shows more.
BUTTON = "{button}"
_MORE_SIZE = 76
_BUTTON_SIZE = 1.2  # For words of size 1.
_MORE_BELOW = 96  # From the message to the middle of this line.
# Below a single alert, with this line in it. Apple TV darkens the bottom, so without
# a note there is more room under the line, which also clears the badge.
_MORE_ROOM_NOTE, _MORE_ROOM = 192, 276
_LINE = 1.16
_CAPITALS = 0.364  # Half the height of a capital letter, for a font size of 1.
# Apple TV puts a badge, such as LIVE, over the bottom right corner of the picture.
_BADGE_LEFT = 1048
_BADGE_TALL = 128  # From the bottom edge to just above the badge.
# The clock beside the time looks as tall as the digits at this size.
_CLOCK = "mdi:clock-outline"
_CLOCK_SIZE = 64
_CLOCK_GAP = 10
# The note about Apple's "Someone is at the door", a little smaller than Apple's words.
_NOTE = "mdi:information-outline"
_NOTE_SIZE = 48
_NOTE_ICON = 52
_NOTE_INDENT = _NOTE_ICON + 16
# The note is in the same row as Apple's badge, and as far from its side as the badge
# is from the other: 41, less the empty edge of the icon.
_NOTE_MARGIN = 37
_NOTE_LINES = 2
_NOTE_TALL = 160  # Leaves as much space above Apple's badge as below it.


@lru_cache(maxsize=256)
def _font(path: str, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


@lru_cache(maxsize=2048)
def _can_draw(char: str) -> bool:
    """Return whether the font has this character, rather than an empty box."""
    if char in " \n":
        return True
    if unicodedata.category(char) in ("Cc", "Cf", "Cs", "Co", "Cn"):
        return False
    font = _font(_MEDIUM, 40)
    missing = font.getmask("\U0010fffd")
    mask = font.getmask(char)
    return (mask.size, bytes(mask)) != (missing.size, bytes(missing))


_SAME = {"٫": ".", "٬": ",", "٪": "%"}


def _instead(char: str) -> str:
    """Return a character that means the same, so that no number changes.

    Without this, leaving out a full-width minus would turn -5 into 5.
    """
    digit = unicodedata.digit(char, None)
    same = str(digit) if digit is not None else _SAME.get(char)
    same = same or unicodedata.normalize("NFKC", char)
    return same if same != char and all(_can_draw(one) for one in same) else ""


def clean(text: str, longest: int = MAX_CHARS) -> str:
    """Tidy the spacing and leave out characters the font cannot draw, such as emoji."""
    text = unicodedata.normalize("NFC", text[: longest * 10])
    text = text.replace("\r\n", "\n").replace("\t", " ")
    kept = "".join(char if _can_draw(char) else _instead(char) for char in text)
    lines = [" ".join(line.split()) for line in kept.split("\n")]
    return "\n".join(line for line in lines if line)[:longest].rstrip()


def _letters_that_fit(word: str, font: ImageFont.FreeTypeFont, width: int) -> int:
    """Return how many letters fit on a line, at least one."""
    low, high = 1, len(word)
    while low < high:
        middle = (low + high + 1) // 2
        if font.getlength(word[:middle]) <= width:
            low = middle
        else:
            high = middle - 1
    return low


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}" if line else word
            if font.getlength(candidate) <= width:
                line = candidate
                continue
            if line:
                lines.append(line)
            # A single word wider than the picture is split across lines.
            while font.getlength(word) > width:
                cut = _letters_that_fit(word, font, width)
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        if line:
            lines.append(line)
    return lines


def _splits_a_word(text: str, font: ImageFont.FreeTypeFont, width: int) -> bool:
    return any(font.getlength(word) > width for word in text.split())


def _shorten(line: str, font: ImageFont.FreeTypeFont, width: int) -> str:
    while line and font.getlength(line + "…") > width:
        line = line[:-1]
    return line.rstrip(" .,;:") + "…"


def _fit(
    text: str, path: str, width: int, height: int, largest: int
) -> tuple[list[str], ImageFont.FreeTypeFont]:
    """Return the lines at the largest size that fits, shortened if none does."""
    for size in range(largest, MIN_SIZE - 1, -4):
        font = _font(path, size)
        if size > MIN_SIZE and _splits_a_word(text, font, width):
            continue
        lines = _wrap(text, font, width)
        if len(lines) * size * _LINE <= height:
            return lines, font
    font = _font(path, MIN_SIZE)
    lines = _wrap(text, font, width)
    room = max(1, int(height / (MIN_SIZE * _LINE)))
    if len(lines) > room:
        lines = [*lines[: room - 1], _shorten(lines[room - 1], font, width)]
    return lines, font


def _draw_lines(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font: ImageFont.FreeTypeFont,
    left: int,
    middle: float,
    fill: tuple[int, int, int],
) -> None:
    step = font.size * _LINE
    y = middle - (len(lines) - 1) * step / 2
    for line in lines:
        # Centre on the capital letters, so text looks level beside the icon.
        draw.text((left, y + font.size * _CAPITALS), line, font=font, fill=fill, anchor="ls")
        y += step


def _digits_width(alerts: list[Alert]) -> float:
    font = _font(_MEDIUM, MIN_SIZE)
    return max(font.getlength(alert.time or "") for alert in alerts)


def _time_width(alerts: list[Alert]) -> int:
    """Return the room to leave for the clock and the time, with a gap before them."""
    widest = _digits_width(alerts)
    return round(widest) + _CLOCK_SIZE + _CLOCK_GAP + 32 if widest else 0


def _draw_time(
    image: Image.Image,
    time: str | None,
    right: int,
    middle: float,
    beside: int,
    widest: float,
    look: Look,
) -> None:
    """Draw the time on the same baseline as the words of size `beside`.

    In a list, `widest` keeps the clocks in one column.
    """
    if not time:
        return
    font = _font(_MEDIUM, MIN_SIZE)
    baseline = middle + beside * _CAPITALS
    ImageDraw.Draw(image).text((right, baseline), time, font=font, fill=look.time, anchor="rs")
    if (clock := icon_mask(_CLOCK, _CLOCK_SIZE)) is not None:
        left = round(right - widest) - _CLOCK_GAP - _CLOCK_SIZE
        top = round(baseline - MIN_SIZE * _CAPITALS - _CLOCK_SIZE / 2)
        image.paste(look.time, (left, top, left + _CLOCK_SIZE, top + _CLOCK_SIZE), clock)


@lru_cache(maxsize=8)
def _rounded(size: tuple[int, int], radius: int) -> Image.Image:
    big = Image.new("L", (size[0] * 4, size[1] * 4))
    ImageDraw.Draw(big).rounded_rectangle(
        (0, 0, size[0] * 4 - 1, size[1] * 4 - 1), radius * 4, fill=255
    )
    return big.resize(size, Image.Resampling.LANCZOS)


@lru_cache(maxsize=4)
def _logo_mask(size: int) -> Image.Image:
    with Image.open(_HERE / "logo.png") as logo:
        return logo.convert("L").resize((size, size), Image.Resampling.LANCZOS)


def _note_lines(look: Look, margin: int) -> list[str]:
    """Return the lines of the note, shortened if it is too long, or none."""
    font = _font(_MEDIUM, _NOTE_SIZE)
    width = _BADGE_LEFT - 12 - margin - _NOTE_INDENT
    note = clean(look.note).replace("\n", " ")
    lines = _wrap(note, font, width)
    # A line for each sentence reads better than a break in the middle of one.
    sentences = _wrap(note.replace(". ", ".\n"), font, width)
    if len(lines) == len(sentences) == _NOTE_LINES:
        lines = sentences
    if len(lines) > _NOTE_LINES:
        last = _shorten(lines[_NOTE_LINES - 1], font, width)
        lines = [*lines[: _NOTE_LINES - 1], last]
    return lines


def _note_height(lines: list[str]) -> int:
    return _NOTE_TALL if lines else 0


def _add_note(
    image: Image.Image, lines: list[str], look: Look, margin: int
) -> Image.Image:
    """Return the picture with the note at the bottom, next to Apple's own words."""
    if not lines:
        return image
    top, tall = image.height, _note_height(lines)
    whole = Image.new("RGB", (WIDTH, top + tall), look.background)
    whole.paste(image, (0, 0))
    draw = ImageDraw.Draw(whole)
    draw.rectangle((0, top - 1, WIDTH, top + 1), fill=look.line)
    font = _font(_MEDIUM, _NOTE_SIZE)
    middle = top + tall / 2
    # Apple TV darkens the bottom of the picture, so this needs the strongest color.
    _draw_lines(draw, lines, font, margin + _NOTE_INDENT, middle, look.title)
    if (mark := icon_mask(_NOTE, _NOTE_ICON)) is not None:
        first = middle - (len(lines) - 1) * _NOTE_SIZE * _LINE / 2
        up = round(first - _NOTE_ICON / 2)
        box = (margin, up, margin + _NOTE_ICON, up + _NOTE_ICON)
        whole.paste(look.title, box, mark)
    return whole


def _height(tall: float, note: int, whole: bool = False) -> int:
    """Return how tall the picture is. Apple TV makes its card as tall as this.

    `note` is the height the note adds afterwards. With `whole`, it is at least as
    tall as a TV is for its width, so that it fills the screen when it is opened.
    """
    least = HEIGHT if whole else MIN_HEIGHT
    # Video needs even sizes.
    return min(MAX_HEIGHT - note, max(least - note, round(tall / 2) * 2))


def _background(
    look: Look, tall: float, note: int, whole: bool = False
) -> Image.Image:
    """Return an empty picture."""
    height = _height(tall, note, whole)
    return Image.new("RGB", (WIDTH, height), look.background)


def _paste_icon(
    image: Image.Image, alert: Alert, left: int, top: int, size: int, look: Look
) -> None:
    """Draw the picture or emoji of an alert, or its icon on a colored tile.

    One without any of these gets the HA2ATV logo.
    """
    if (art := look.pictures.get(alert.art or "")) is not None:
        # In a tall photo of a person, the face is above the middle.
        square = ImageOps.fit(art, (size, size), centering=(0.5, 0.3))
        image.paste(square, (left, top), _rounded((size, size), round(size * 0.225)))
        return
    if alert.icon and alert.icon.startswith(PREFIX):
        emoji = emoji_picture(alert.icon.removeprefix(PREFIX), round(size * 0.98))
        if emoji is not None:
            corner = (left + (size - emoji.width) // 2, top + (size - emoji.height) // 2)
            image.paste(emoji, corner, emoji)
            return
    glyph = round(size * 0.76)
    mask = icon_mask(alert.icon, glyph) if alert.icon else None
    if mask is None:
        # The logo has no empty border of its own, unlike the icons.
        glyph = round(size * 0.62)
        mask = _logo_mask(glyph)
    color = TILE_COLORS[alert.color or look.icon_color]
    tile = Image.new("RGB", (size, size), color)
    inset = (size - glyph) // 2
    tile.paste(_WHITE, (inset, inset, inset + glyph, inset + glyph), mask)
    image.paste(tile, (left, top), _rounded((size, size), round(size * 0.225)))


def _fit_message(
    text: str, path: str, width: int, height: int, largest: int
) -> tuple[list[str], ImageFont.FreeTypeFont]:
    """Fit a message, a touch smaller if that saves a second line."""
    lines, font = _fit(text, path, width, height, largest)
    if len(lines) == 2 and font.size == largest:
        for size in (largest - 4, largest - 8):
            smaller = _font(path, size)
            if len(one := _wrap(text, smaller, width)) == 1:
                return one, smaller
    return lines, font


def _button(across: int, color: Color, inside: Color) -> Image.Image:
    """Draw the TV button of the Siri Remote: a screen on its stand, in a circle."""
    size = across * 4
    image = Image.new("RGB", (size, size), inside)
    draw = ImageDraw.Draw(image)
    draw.ellipse((0, 0, size - 1, size - 1), fill=color)
    box = (size * 0.25, size * 0.29, size * 0.75, size * 0.62)
    draw.rounded_rectangle(box, size * 0.05, outline=inside, width=round(size * 0.055))
    stand = (size * 0.37, size * 0.68, size * 0.63, size * 0.73)
    draw.rounded_rectangle(stand, size * 0.025, fill=inside)
    return image.resize((across, across), Image.Resampling.LANCZOS)


def _more_width(parts: list[str], size: int) -> float:
    """Return the width of the words, with the button and a space on both sides of it."""
    font = _font(_SEMIBOLD, size)
    words = sum(font.getlength(part) for part in parts)
    return words + size * _BUTTON_SIZE + size * 0.3 * len(parts)


def _draw_more(
    image: Image.Image, text: str, look: Look, width: int, middle: int
) -> None:
    """Say which button shows more, as large as fits in `width`."""
    before, _, after = text.partition(BUTTON)
    before, after = before.strip(), after.strip()
    parts = [part for part in (before, after) if part]
    size = _MORE_SIZE
    while size > _MORE_SIZE // 2 and _more_width(parts, size) > width:
        size -= 2
    font = _font(_SEMIBOLD, size)
    draw = ImageDraw.Draw(image)
    left = _MARGIN
    if before:
        _draw_lines(draw, [before], font, left, middle, look.title)
        left += round(font.getlength(before) + size * 0.3)
    across = round(size * _BUTTON_SIZE)
    image.paste(
        _button(across, look.title, look.background), (left, middle - across // 2)
    )
    if after:
        left += round(across + size * 0.3)
        _draw_lines(draw, [after], font, left, middle, look.title)


def _draw_with_art(
    alert: Alert, look: Look, note: int, whole: bool, more: str, art: Image.Image
) -> Image.Image | None:
    """Draw a large picture with the words beside it, or None if they need more room."""
    size = _ART_NOTE if note else _ART
    left = _MARGIN + size + 52
    width = WIDTH - 72 - left
    title = clean(alert.title or "").replace("\n", " ")
    message = clean(alert.message) or look.fallback
    parts = []
    for text, path, largest, least, most, fill, space in (
        (title, _SEMIBOLD, look.title_size, 56, 2, look.title, 0),
        (message, _MEDIUM, look.message_size, 56, 4, look.message, 10),
        (alert.time, _MEDIUM, 64, 64, 1, look.time, 16),
    ):
        if not text:
            continue
        fits = []
        for points in range(largest, least - 1, -4):
            font = _font(path, points)
            lines = _wrap(text, font, width)
            if len(lines) <= most and not _splits_a_word(text, font, width):
                fits.append((lines, font))
        if fits:
            # A little smaller is better than a line that breaks.
            unbroken = text.count("\n") + 1
            lines, font = next((one for one in fits if len(one[0]) == unbroken), fits[0])
        elif text is title:
            lines = [*lines[: most - 1], _shorten(lines[most - 1], font, width)]
        else:
            return None
        parts.append((lines, font, fill, space if parts else 0))
    tall = sum(len(lines) * font.size * _LINE + space for lines, font, _, space in parts)
    # Without a note, the words stay clear of Apple's badge at the bottom.
    content = max(size + 160, tall + 2 * (56 if note else _BADGE_TALL))
    below = ((_MORE_ROOM_NOTE if note else _MORE_ROOM) - 80) if more else 0
    image = _background(look, content + below, note, whole)
    middle = (image.height - below) / 2
    up = round(middle - size / 2)
    square = ImageOps.fit(
        art, (size, size), Image.Resampling.LANCZOS, centering=(0.5, 0.3)
    )
    image.paste(square, (_MARGIN, up), _rounded((size, size), 60))
    draw = ImageDraw.Draw(image)
    y = middle - tall / 2
    for lines, font, fill, space in parts:
        block = len(lines) * font.size * _LINE
        _draw_lines(draw, lines, font, left, y + space + block / 2, fill)
        y += space + block
    if more:
        line = image.height - below - 80 + _MORE_BELOW
        _draw_more(image, more, look, WIDTH - 2 * _MARGIN, line)
    return image


def _draw_one(
    alert: Alert, look: Look, note: int, whole: bool = False, more: str = ""
) -> tuple[Image.Image, bool]:
    """Draw one alert; also return whether its message had to be cut short.

    `more` is what to say about seeing more full screen.
    """
    if (art := look.pictures.get(alert.art or "")) is not None:
        if (image := _draw_with_art(alert, look, note, whole, more, art)) is not None:
            return image, False
    margin, below = _MARGIN, _PADDING
    if more:
        below = _MORE_ROOM_NOTE if note else _MORE_ROOM
    title = clean(alert.title or "").replace("\n", " ")
    message = clean(alert.message) or look.fallback
    icon = look.icon_size
    # The top row holds the icon, the title and the time, whichever there are.
    head = icon or (round(look.title_size * _LINE) if title or alert.time else 0)
    gap = (36 if icon else 20) if head else 0
    # A title with a word too long to sit beside the time gets a line of its own.
    room = WIDTH - 2 * margin - (icon + 36 if icon else 0) - _time_width([alert])
    above: tuple[list[str], ImageFont.FreeTypeFont] | None = None
    under = 0
    beside_it = bool(icon or alert.time)
    if beside_it and _splits_a_word(title, _font(_SEMIBOLD, MIN_SIZE), room):
        above = _fit(title, _SEMIBOLD, WIDTH - 2 * margin, 200, look.title_size)
        under = round(len(above[0]) * above[1].size * _LINE) + 8
    path, largest = (
        (_MEDIUM, look.message_size) if title else (_SEMIBOLD, look.plain_size)
    )
    tall = MAX_HEIGHT - note - _MARGIN - below - head - gap - under
    narrow = _BADGE_LEFT - margin
    lines, font = _fit_message(message, path, WIDTH - 2 * margin, tall, largest)
    block = len(lines) * font.size * _LINE
    content = head + gap + under + block
    # A last line that comes down to Apple's badge stays clear of it.
    height = _height(_MARGIN + content + below, note, whole)
    low = _MARGIN + content > height + note - _BADGE_TALL
    if low and font.getlength(lines[-1]) > narrow:
        lines, font = _fit_message(message, path, narrow, tall, largest)
        block = len(lines) * font.size * _LINE
        content = head + gap + under + block
    image = _background(look, _MARGIN + content + below, note, whole)
    draw = ImageDraw.Draw(image)
    top = _MARGIN
    right = WIDTH - margin
    left = margin
    if icon:
        _paste_icon(image, alert, margin, top, icon, look)
        left += icon + 36
    beside = MIN_SIZE
    if above:
        _draw_lines(
            draw, *above, margin, top + head + gap + (under - 8) / 2, look.title
        )
    elif title:
        heading, bold = _fit(title, _SEMIBOLD, room, head, look.title_size)
        _draw_lines(draw, heading, bold, left, top + head / 2, look.title)
        if len(heading) == 1:
            beside = bold.size
    _draw_time(
        image, alert.time, right, top + head / 2, beside, _digits_width([alert]), look
    )
    middle = top + head + gap + under + block / 2
    fill = look.message if title else look.title
    _draw_lines(draw, lines, font, margin, middle, fill)
    if more:
        _draw_more(
            image, more, look, WIDTH - 2 * margin, round(_MARGIN + content) + _MORE_BELOW
        )
    # Wrapping only moves spaces, so any other difference means words were lost.
    whole = "".join(message.split()) == "".join("".join(lines).split())
    return image, not whole


def _any_splits(texts: list[tuple[str, str]], widths: list[int], size: int) -> bool:
    """Return whether a word in a list is too long for its line."""
    bold, medium = _font(_SEMIBOLD, size), _font(_MEDIUM, size)
    return any(
        _splits_a_word(title, bold, wide)
        or _splits_a_word(message, medium if title else bold, wide)
        for (title, message), wide in zip(texts, widths, strict=True)
    )


def _fit_rows(
    texts: list[tuple[str, str]],
    widths: list[int],
    under: list[int],
    tall: float,
    look: Look,
    extra: int,
) -> tuple[list[list[tuple[str, ImageFont.FreeTypeFont, Color]]], int] | None:
    """Wrap each row's words at the largest size that fits, or return None.

    A message has the space `under` the time if there is a title beside the time.
    `extra` is the number of lines to leave for the time.
    """
    for size in range(look.row_size, MIN_SIZE - 1, -4):
        bold, medium = _font(_SEMIBOLD, size), _font(_MEDIUM, size)
        blocks = []
        if _any_splits(texts, widths, size):
            continue
        for (title, message), wide, below in zip(texts, widths, under, strict=True):
            lines = [(line, bold, look.title) for line in _wrap(title, bold, wide)]
            wide = below if title else min(wide, below)
            body = (medium, look.message) if title else (bold, look.title)
            lines += [(line, *body) for line in _wrap(message, body[0], wide)]
            blocks.append(lines)
        if all((len(lines) + extra) * size * _LINE <= tall for lines in blocks):
            return blocks, size
    return None


def _draw_rows(
    alerts: list[Alert], look: Look, note: int, whole: bool = False
) -> Image.Image | None:
    """Draw several alerts as a list, or return None if they do not fit."""
    count = len(alerts)
    # Four rows need the whole picture.
    edge = 24 if count == 4 and not note else 40
    least = (HEIGHT - note - 2 * edge) / count  # Fills the screen when opened.
    tallest = max(_ROW_TALL[count], least)
    tile = min(look.icon_size, 111 if count == 4 else 140, round(tallest) - 24)
    left = _MARGIN + (tile + 36 if tile else 0)
    room = _time_width(alerts)
    widest = _digits_width(alerts)
    texts = [
        (clean(a.title or "").replace("\n", " "), clean(a.message) or look.fallback)
        for a in alerts
    ]
    # The last of four times would sit under Apple's badge, so the column moves in.
    right = WIDTH - _MARGIN if count < 4 else _BADGE_LEFT - 12
    widths = [right - room - left] * count
    if not room:
        widths = [WIDTH - _MARGIN - left] * (count - 1) + [_BADGE_LEFT - left]
    # With a word too long to sit beside the time, every time goes under the words.
    under = bool(room) and _any_splits(texts, widths, MIN_SIZE)
    if under:
        widths = [WIDTH - _MARGIN - left] * count
        right = left + _CLOCK_SIZE + _CLOCK_GAP + round(widest)
    messages = [WIDTH - _MARGIN - left] * count
    if not note:
        messages[-1] = _BADGE_LEFT - 12 - left
    fitted = _fit_rows(
        texts, widths, messages, tallest - _LEAST_BETWEEN, look, int(under)
    )
    if fitted is None:
        return None
    blocks, size = fitted
    lines = max(len(block) for block in blocks) + under
    row = min(tallest, max(200 if count < 4 else 0, lines * size * _LINE + _BETWEEN))
    if whole:
        row = max(row, least)
    foot = 0.0
    if room and not under and not note and count < 4:
        # Space under the last time, to keep it above Apple's badge.
        middle = row / 2 + (len(blocks[-1]) - 1) * size * _LINE / 2
        foot = max(0.0, _BADGE_TALL + 12 + size * _CAPITALS - middle - edge)
        if whole:
            # The rows give up the space, so that the list still fills the screen.
            foot /= 1 - 1 / (2 * count)
            row -= foot / count
    image = _background(look, count * row + 2 * edge + foot, note)
    draw = ImageDraw.Draw(image)
    for index, lines in enumerate(blocks):
        top = edge + index * row
        if index:
            # The line starts under the words, as it does in Apple's own lists.
            line = (left, round(top) - 1, WIDTH - _MARGIN, round(top) + 1)
            draw.rectangle(line, fill=look.line)
        if tile:
            icon_top = round(top + (row - tile) / 2)
            _paste_icon(image, alerts[index], _MARGIN, icon_top, tile, look)
        y = top + row / 2 - (len(lines) + under - 1) * size * _LINE / 2
        beside = y + len(lines) * size * _LINE if under else y
        _draw_time(image, alerts[index].time, right, beside, size, widest, look)
        for line, font, fill in lines:
            _draw_lines(draw, [line], font, left, y, fill)
            y += size * _LINE
    return image


def draw_alerts(
    alerts: list[Alert],
    look: Look | None = None,
    *,
    whole: bool = False,
    more: str = "",
    has_more: bool = False,
) -> tuple[bytes, int, bool]:
    """Draw as many alerts as fit.

    `more` is said about a single alert if words had to be left out, or in any case
    with `has_more`. Return the JPEG, how many alerts are in it, and whether words
    had to be left out.
    """
    look = look or Look()
    note, margin, cut = _note_lines(look, _NOTE_MARGIN), _NOTE_MARGIN, False
    tall = _note_height(note)
    for count in range(min(len(alerts), MAX_ROWS), 1, -1):
        if (image := _draw_rows(alerts[:count], look, tall, whole)) is not None:
            break
    else:
        count = 1
        note = _note_lines(look, margin)
        tall = _note_height(note)
        hint = more if has_more else ""
        image, cut = _draw_one(alerts[0], look, tall, whole, hint)
        if cut and note:
            # The message matters more than the note, so it gets the room.
            note = []
            image, cut = _draw_one(alerts[0], look, 0, whole, hint)
        if cut and more and not hint:
            image, _ = _draw_one(alerts[0], look, 0, whole, more)
    return jpeg(_add_note(image, note, look, margin)), count, cut


def jpeg(image: Image.Image) -> bytes:
    """Return a picture as a JPEG."""
    out = BytesIO()
    image.save(out, "JPEG", quality=92, subsampling=0)
    return out.getvalue()
