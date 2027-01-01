"""Plays the video of an alert, and notices when it is opened or closed."""

import asyncio
from collections.abc import Callable, Iterator
from dataclasses import dataclass
import logging
from pathlib import Path
import shlex
import shutil
import socket
import struct
import tempfile
from typing import Any

from homeassistant.components.homekit.const import DOMAIN as HOMEKIT_DOMAIN
from homeassistant.core import HomeAssistant

from .repeats import was_closed

_LOGGER = logging.getLogger(__name__)

# Apple TV asks for this size only at full screen. The pop-up itself gets less.
FULL_SCREEN_WIDTH = 1920
_PACKET = 188  # Bytes, in the kind of video used here.


@dataclass(frozen=True, slots=True)
class Clip:
    """One second of video of the alert, and of its full-screen page if it has one."""

    small: bytes
    page: bytes | None = None
    # Returns the newest second of a page that changes, once there is one.
    live: Callable[[], bytes | None] | None = None


@dataclass(slots=True)
class _Viewer:
    """Someone who has the video open, with what was on it when it started."""

    clip: Clip
    seen: Callable[[], None]
    full_screen: bool = False


class VideoWatch:
    """Feeds the player that HomeKit Bridge starts for each viewer.

    The player reads the video from one socket, so what it shows can change while it
    plays, and reports its progress to another. Only Home Assistant's own user can
    open them. The report ends when the player does.
    """

    def __init__(
        self, hass: HomeAssistant, opened: Callable[[], Callable[[], None]]
    ) -> None:
        """Set up. `opened` returns what to call once that viewer has seen the video."""
        self.hass = hass
        self.clip: Clip | None = None
        self._opened = opened
        self._folder: Path | None = None
        self._servers: list[asyncio.Server] = []
        # By the process number of the player, which HomeKit Bridge knows as well.
        self._viewers: dict[int, _Viewer] = {}
        # Those whose number the system does not tell.
        self._nameless: list[_Viewer] = []
        self._changed_cameras: list[Any] = []
        # Sizes asked for before the player came to read.
        self._early: dict[int, int] = {}
        self._warned = False

    async def async_start(self) -> None:
        """Start listening."""
        try:
            self._folder = Path(
                await self.hass.async_add_executor_job(tempfile.mkdtemp, "", "ha2atv-")
            )
            for name, answer in (
                ("video", self._async_play),
                ("progress", self._async_follow),
            ):
                self._servers.append(
                    await asyncio.start_unix_server(answer, self._folder / name)
                )
        except (OSError, NotImplementedError) as err:
            _LOGGER.warning("Notifications cannot be opened on Apple TV: %r", err)
            self._close()

    async def async_stop(self) -> None:
        """Stop listening. A video that is open plays on until it is closed."""
        self._close()
        self._leave_cameras()
        if self._folder is not None:
            await self.hass.async_add_executor_job(shutil.rmtree, self._folder, True)
            self._folder = None

    def _close(self) -> None:
        for server in self._servers:
            server.close()
        self._servers.clear()
        self._early.clear()

    @property
    def reading(self) -> bool:
        """Return whether someone has the video open full screen."""
        viewers = (*self._viewers.values(), *self._nameless)
        return any(viewer.full_screen for viewer in viewers)

    @property
    def _running(self) -> bool:
        return bool(self._servers) and not self.hass.is_stopping

    def source(self, *, report: bool) -> str | None:
        """Return the player options for the video, or None if there is none.

        With `report`, the player also tells when it ends.
        """
        if not self._servers or self._folder is None or self.clip is None:
            return None
        options = ""
        if report:
            options = f"-progress {shlex.quote(f'unix:{self._folder / "progress"}')} "
        # Without the time limit, the player waits seconds to learn more of the video.
        return (
            f"{options}-re -analyzeduration 500000 -f mpegts "
            f"-i {shlex.quote(f'unix:{self._folder / "video"}')}"
        )

    async def _async_play(
        self, _reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Send one second of video every second, for as long as the player reads."""
        player = _process(writer)
        if self.clip is None:
            writer.close()
            return
        viewer = _Viewer(self.clip, self._opened())
        if player:
            self._viewers[player] = viewer
            if width := self._early.pop(player, None):
                self._size_changed(player, width)
        else:
            self._nameless.append(viewer)
        counts: dict[int, int] = {}
        start = self.hass.loop.time()
        second = 0
        newest = None
        try:
            while True:
                page = None
                if viewer.full_screen:
                    # Once this has stopped, the last second shows until it is closed.
                    if viewer.clip.live and self._running:
                        newest = viewer.clip.live() or newest
                    page = newest or viewer.clip.page
                writer.write(numbered(page or viewer.clip.small, counts))
                await writer.drain()
                # The first two go together, so that the player never runs dry.
                await asyncio.sleep(max(0, start + second - self.hass.loop.time()))
                second += 1
        except OSError:
            pass  # The player ended.
        finally:
            if self._viewers.get(player) is viewer:
                del self._viewers[player]
            elif viewer in self._nameless:
                self._nameless.remove(viewer)
            writer.close()

    async def _async_follow(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Notice when a person closes the video."""
        seen = self._opened()
        start = self.hass.loop.time()
        report = b""
        try:
            while part := await reader.read(4096):
                report = (report + part)[-200:]
        except OSError:
            return
        finally:
            writer.close()
        # Home Assistant ends every video when it stops, which nobody asked for.
        if self._running and was_closed(self.hass.loop.time() - start, report):
            seen()

    def follow_size(self, entity_id: str) -> None:
        """Have HomeKit Bridge tell when Apple TV asks for another size of video.

        Home Assistant accepts such a request without passing it on, so this puts a
        step in between. Without it, an opened alert only shows its short form.
        """
        try:
            cameras = list(_homekit_cameras(self.hass, entity_id))
            for camera in cameras:
                if getattr(camera.reconfigure_stream, "ha2atv", None) is not self:
                    camera.reconfigure_stream = self._step(camera)
            self._changed_cameras = cameras
        except Exception as err:  # Whatever may have changed in Home Assistant.
            if not self._warned:
                _LOGGER.warning("Details will not show on Apple TV: %r", err)
            self._warned = True

    def _step(self, camera: Any) -> Callable[..., Any]:
        original = camera.reconfigure_stream
        if hasattr(original, "ha2atv"):  # Never one step on top of another.
            original = original.before

        async def _changed(session: dict[str, Any], config: dict[str, Any]) -> bool:
            changed = await original(session, config)
            try:
                if changed:
                    self._size_changed(session.get("ffmpeg_pid"), config.get("width"))
            except Exception:
                _LOGGER.exception("Could not follow the size of the video")
            return changed

        _changed.ha2atv = self  # type: ignore[attr-defined]
        _changed.before = original  # type: ignore[attr-defined]
        return _changed

    def _leave_cameras(self) -> None:
        """Take the step out again, unless something else came on top of it."""
        for camera in self._changed_cameras:
            step = camera.reconfigure_stream
            if getattr(step, "ha2atv", None) is self:
                camera.reconfigure_stream = step.before
        self._changed_cameras.clear()

    def _size_changed(self, player: int | None, width: int | None) -> None:
        if not self._running or width is None:
            return
        viewer = self._viewers.get(player or 0)
        # With two nameless viewers, a guess could show one what the other opened.
        if viewer is None and len(self._nameless) == 1:
            viewer = self._nameless[0]
        if viewer is None:
            if player:
                if len(self._early) > 8:  # From players that never came.
                    self._early.clear()
                self._early[player] = width
            return
        viewer.full_screen = width >= FULL_SCREEN_WIDTH
        if viewer.full_screen:
            viewer.seen()


def _homekit_cameras(hass: HomeAssistant, entity_id: str) -> Iterator[Any]:
    """Return the HomeKit accessories of a camera, alone or inside a bridge."""
    for entry in hass.config_entries.async_loaded_entries(HOMEKIT_DOMAIN):
        driver = entry.runtime_data.homekit.driver
        if driver is None or (top := driver.accessory) is None:
            continue
        for accessory in (top, *getattr(top, "accessories", {}).values()):
            if getattr(accessory, "entity_id", None) == entity_id and hasattr(
                accessory, "reconfigure_stream"
            ):
                yield accessory


def _process(writer: asyncio.StreamWriter) -> int:
    """Return the number of the process at the other end, or 0 if it is unknown."""
    if not hasattr(socket, "SO_PEERCRED"):
        return 0
    size = struct.calcsize("3i")
    peer = writer.get_extra_info("socket")
    data = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, size)
    return struct.unpack("3i", data)[0]


def numbered(clip: bytes, counts: dict[int, int]) -> bytes:
    """Return a clip whose packets count on from the clip sent before it.

    A player takes a gap in these numbers for damage.
    """
    data = bytearray(clip)
    for start in range(0, len(data) - _PACKET + 1, _PACKET):
        kind = (data[start + 1] & 0x1F) << 8 | data[start + 2]
        if data[start + 3] & 0x10:
            counts[kind] = (counts.get(kind, -1) + 1) & 0x0F
        data[start + 3] = data[start + 3] & 0xF0 | counts.get(kind, 0)
    return bytes(data)
