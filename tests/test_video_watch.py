"""Run inside the Home Assistant image, or anywhere with stand-ins for it."""

import asyncio
import importlib
import sys
import types
import unittest

import support  # noqa: F401

try:
    import homeassistant.components.homekit.const  # noqa: F401
except ImportError:
    for name in ("", ".components", ".components.homekit"):
        sys.modules.setdefault(f"homeassistant{name}", types.ModuleType("stand_in"))
    const = types.ModuleType("const")
    const.DOMAIN = "homekit"
    sys.modules["homeassistant.components.homekit.const"] = const
    core = types.ModuleType("core")
    core.HomeAssistant = object
    sys.modules["homeassistant.core"] = core

video_watch = importlib.import_module("alerts_under_test.video_watch")
PACKET = b"\x47\x01\x00\x10" + bytes(184)
SMALL, PAGE = PACKET, PACKET[:-1] + b"\x01"


class Hass:
    is_stopping = False

    def __init__(self):
        self.loop = asyncio.get_running_loop()
        self.config_entries = self
        self.cameras = []

    async def async_add_executor_job(self, work, *args):
        return work(*args)

    def async_loaded_entries(self, _domain):
        return [
            types.SimpleNamespace(
                runtime_data=types.SimpleNamespace(
                    homekit=types.SimpleNamespace(
                        driver=types.SimpleNamespace(accessory=camera)
                    )
                )
            )
            for camera in self.cameras
        ]


class Camera:
    entity_id = "camera.doorbell"
    accepts = True

    async def reconfigure_stream(self, _session, _config):
        return self.accepts


class WatchTest(unittest.IsolatedAsyncioTestCase):
    """Only the viewer who opens an alert sees its page."""

    async def asyncSetUp(self):
        self.hass, self.seen, self.pids = Hass(), [], iter((7, 8))
        self.hass.cameras = [Camera()]
        self.watch = video_watch.VideoWatch(self.hass, self.opened)
        await self.watch.async_start()
        self.watch.clip = video_watch.Clip(SMALL, PAGE)
        self.watch.follow_size("camera.doorbell")
        self.real = video_watch._process
        video_watch._process = lambda _writer: next(self.pids)
        self.players = []

    async def asyncTearDown(self):
        video_watch._process = self.real
        for _, writer in self.players:
            writer.close()
        await self.watch.async_stop()

    def opened(self):
        number = len(self.seen)
        self.seen.append(False)

        def _seen():
            self.seen[number] = True

        return _seen

    async def play(self):
        path = self.watch._folder / "video"
        player = await asyncio.open_unix_connection(path)
        self.players.append(player)
        for _ in range(2):  # The first two go together.
            await player[0].readexactly(188)
        return player[0]

    async def resize(self, pid, width=1920):
        return await self.hass.cameras[0].reconfigure_stream(
            {"ffmpeg_pid": pid}, {"width": width}
        )

    async def shows(self, reader):
        packet = await asyncio.wait_for(reader.readexactly(188), 3)
        return "page" if packet[-1] else "small"

    async def test_only_the_one_who_opens_it_sees_the_page(self):
        first, second = await self.play(), await self.play()
        await self.resize(7)
        self.assertEqual(await self.shows(first), "page")
        self.assertEqual(await self.shows(second), "small")
        self.assertEqual(self.seen, [True, False])

    async def test_back_to_small(self):
        player = await self.play()
        await self.resize(7)
        self.assertEqual(await self.shows(player), "page")
        await self.resize(7, 640)
        self.assertEqual(await self.shows(player), "small")

    async def test_reading_until_it_is_closed(self):
        _, writer = await self.play(), self.players[0][1]
        self.assertFalse(self.watch.reading)
        await self.resize(7)
        self.assertTrue(self.watch.reading)
        writer.close()
        for _ in range(40):
            if not self.watch.reading:
                break
            await asyncio.sleep(0.1)
        self.assertFalse(self.watch.reading)

    async def test_follows_no_longer_once_it_has_stopped(self):
        asked = []

        def _live():
            asked.append(1)
            return PAGE

        self.watch.clip = video_watch.Clip(SMALL, SMALL, _live)
        player = await self.play()
        await self.resize(7)
        self.assertEqual(await self.shows(player), "page")
        await self.watch.async_stop()
        before = len(asked)
        self.assertEqual(await self.shows(player), "page")
        self.assertEqual(await self.shows(player), "page")
        self.assertEqual(len(asked), before)

    async def test_a_size_asked_for_early(self):
        await self.resize(7)
        self.assertEqual(await self.shows(await self.play()), "page")

    async def test_no_guess_between_two_without_a_number(self):
        self.pids = iter((0, 0))
        first, second = await self.play(), await self.play()
        await self.resize(9)
        self.assertEqual(await self.shows(first), "small")
        self.assertEqual(await self.shows(second), "small")
        self.assertEqual(self.seen, [False, False])

    async def test_one_without_a_number(self):
        self.pids = iter((0,))
        player = await self.play()
        await self.resize(9)
        self.assertEqual(await self.shows(player), "page")

    async def test_a_refused_change_is_not_seen(self):
        self.hass.cameras[0].accepts = False
        player = await self.play()
        self.assertFalse(await self.resize(7))
        self.assertEqual(await self.shows(player), "small")
        self.assertEqual(self.seen, [False])

    async def test_the_camera_is_left_as_it_was(self):
        camera = self.hass.cameras[0]
        self.assertTrue(hasattr(camera.reconfigure_stream, "ha2atv"))
        await self.watch.async_stop()
        self.assertFalse(hasattr(camera.reconfigure_stream, "ha2atv"))
        self.assertTrue(await self.resize(7))


if __name__ == "__main__":
    unittest.main()
