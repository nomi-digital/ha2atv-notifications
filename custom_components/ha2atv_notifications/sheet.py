"""The full-screen page: placed in the same points, drawn as sharp as wanted."""

from PIL import Image, ImageDraw, ImageFont

from .alert_queue import Alert
from .render import HEIGHT, WIDTH, Color, Look, _font, _paste_icon, _rounded

type Box = tuple[float, float, float, float]


class Sheet:
    """A page of 1280 points wide, with `look.sharp` pixels for each point.

    Words are measured at the size in points, so a sharper page has the same layout.
    """

    def __init__(
        self, look: Look, height: int = HEIGHT, background: Color | None = None
    ) -> None:
        """Start with an empty page."""
        self.sharp = look.sharp
        self.width, self.height = WIDTH, height
        # Video needs even sizes.
        size = (round(WIDTH * self.sharp / 2) * 2, round(height * self.sharp / 2) * 2)
        self.image = Image.new("RGB", size, background or look.background)
        self._draw = ImageDraw.Draw(self.image)

    def pixels(self, points: float) -> int:
        """Return how many whole pixels this is."""
        return round(points * self.sharp)

    def copy(self) -> "Sheet":
        """Return a page to draw more on, which leaves this one as it is."""
        other = object.__new__(Sheet)
        other.sharp, other.width, other.height = self.sharp, self.width, self.height
        other.image = self.image.copy()
        other._draw = ImageDraw.Draw(other.image)
        return other

    def text(
        self,
        spot: tuple[float, float],
        text: str,
        *,
        font: ImageFont.FreeTypeFont,
        fill: Color,
        anchor: str,
    ) -> None:
        """Draw words. The size of the font is in points."""
        if self.sharp != 1:
            font = _font(font.path, font.size * self.sharp)
            spot = (spot[0] * self.sharp, spot[1] * self.sharp)
        self._draw.text(spot, text, font=font, fill=fill, anchor=anchor)

    def rectangle(self, box: Box, fill: Color) -> None:
        """Fill a box, with its right and bottom edge included."""
        left, top, right, bottom = box
        self._draw.rectangle(
            (
                self.pixels(left),
                self.pixels(top),
                self.pixels(right + 1) - 1,
                self.pixels(bottom + 1) - 1,
            ),
            fill=fill,
        )

    def panel(self, box: Box, radius: int, fill: Color) -> None:
        """Fill a box with round corners."""
        left, top, right, bottom = (self.pixels(edge) for edge in box)
        mask = _rounded((right - left, bottom - top), self.pixels(radius))
        self.image.paste(fill, (left, top, right, bottom), mask)

    def icon(self, alert: Alert, left: int, top: int, size: int, look: Look) -> None:
        """Draw the icon or picture of an alert."""
        _paste_icon(
            self.image,
            alert,
            self.pixels(left),
            self.pixels(top),
            self.pixels(size),
            look,
        )
