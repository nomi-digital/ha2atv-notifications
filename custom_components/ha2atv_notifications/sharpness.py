"""Decides how sharp the full-screen page is."""

SHARP = 1.5  # 1920 pixels wide, the most that HomeKit has.
_SLOW_SECONDS = 0.6  # A page that changes needs a new video every second.
_MOST_SLOW = 3  # In a row, as any computer is busy at times.


class Sharpness:
    """Starts sharp, and gives that up on a computer that is too slow for it."""

    def __init__(self) -> None:
        """Start sharp."""
        self.now: float = SHARP
        self._slow = 0

    def took(self, seconds: float) -> None:
        """Take in how long it took to make one second of video."""
        self._slow = self._slow + 1 if seconds > _SLOW_SECONDS else 0
        if self._slow >= _MOST_SLOW:
            self.now = 1
