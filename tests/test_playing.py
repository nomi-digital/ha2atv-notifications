"""The page that follows a music player."""

from datetime import UTC, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace
import unittest
from unittest import mock

from PIL import Image
from support import playing, render

NOW = datetime(2027, 1, 2, 10, 0, tzinfo=UTC)
LOOK = render.make_look()


def player(state="playing", **its):
    its = {"media_title": "Tidal Lights", "media_duration": 222, **its}
    return SimpleNamespace(state=state, attributes=its, name="Kitchen")


class SongTest(unittest.TestCase):
    def test_reads_what_plays(self):
        song = playing.song_of(player(media_artist="Nova", media_album_name="tidal lights"))
        self.assertEqual(song, playing.Song("Tidal Lights", "Nova", "", "Kitchen", 222))

    def test_nothing_plays(self):
        for state in (None, player("off"), player("unavailable"), player(media_title=None)):
            self.assertIsNone(playing.song_of(state))

    def test_odd_values_do_no_harm(self):
        for odd in ("x", None, -1, float("nan"), float("inf"), 0):
            with self.subTest(odd=odd):
                self.assertIsNone(playing.song_of(player(media_duration=odd)).duration)

    def test_position_moves_only_while_it_plays(self):
        since = NOW - timedelta(seconds=10)
        its = {"media_position": 30, "media_position_updated_at": since}
        self.assertEqual(playing.position_of(player(**its), NOW), 40)
        self.assertEqual(playing.position_of(player("paused", **its), NOW), 30)
        its["media_position_updated_at"] = since.isoformat()
        self.assertEqual(playing.position_of(player(**its), NOW), 40)
        its["media_position_updated_at"] = None
        self.assertIsNone(playing.position_of(player(**its), NOW))

    def test_clock(self):
        for seconds, text in ((0, "0:00"), (74.9, "1:14"), (3911, "1:05:11")):
            self.assertEqual(playing.clock(seconds), text)


class DrawTest(unittest.TestCase):
    def test_stays_above_the_words_of_apple_tv(self):
        long = "A name that goes on and on and on for a very long while indeed"
        song = playing.Song(long, long, long, long, 222)
        image, top = playing.draw_song(song, None, LOOK)
        for played in (0, 1, 221, 222, 999):
            playing.draw_bar(image, top, played, 222, LOOK)
        image = image.image
        low = image.crop((0, 548, 1280, 720))
        self.assertEqual(low.getcolors(), [(1280 * 172, LOOK.background)])
        right = image.crop((1217, 0, 1280, 720))
        self.assertEqual(len(right.getcolors()), 1)


class PlayingTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.state = self._at(0)
        self.made = []
        self.tasks = []

        async def _in_executor(job, *args):
            return job(*args)

        async def _make(page):
            self.made.append(page)
            return b"video %d" % len(self.made)

        hass = SimpleNamespace(
            states=SimpleNamespace(get=lambda _: self.state),
            async_add_executor_job=_in_executor,
        )
        self.hass = hass
        self.follow = playing.Playing(
            hass, LOOK, _make, self.tasks.append, "media_player.kitchen"
        )
        self.time = 100.0
        hass.loop = SimpleNamespace(time=lambda: self.time)
        cover = BytesIO()
        Image.new("RGB", (50, 50), "red").save(cover, "PNG")
        patch = mock.patch.object(
            playing, "async_entity_picture", mock.AsyncMock(return_value=cover.getvalue())
        )
        self.cover = patch.start()
        self.addCleanup(patch.stop)

    def _at(self, position, title="Tidal Lights"):
        return player("paused", media_title=title, media_position=position)

    async def _second(self):
        clip = self.follow.clip()
        while self.tasks:
            await self.tasks.pop(0)
        self.time += 1
        return clip

    async def test_follows_second_by_second(self):
        clips = []
        for position in range(3):
            self.state = self._at(position)
            clips.append(await self._second())
        self.assertEqual(clips, [None, b"video 1", b"video 2"])
        self.assertEqual(self.cover.await_count, 1)
        self.state = self._at(3, "Next")
        await self._second()
        self.assertEqual(self.cover.await_count, 2)

    async def test_a_pause_needs_no_new_video(self):
        for _ in range(4):
            await self._second()
        self.assertEqual(len(self.made), 1)

    async def test_two_viewers_share_a_second(self):
        self.follow.clip()
        self.follow.clip()
        self.assertEqual(len(self.tasks), 1)
        await self.tasks.pop()

    async def test_keeps_the_last_song_when_it_stops(self):
        await self._second()
        self.state = player("off")
        self.assertEqual([await self._second() for _ in range(3)], [b"video 1"] * 3)
        self.state = self._at(9)
        self.time += 5
        await self._second()
        self.assertEqual(await self._second(), b"video 2")

    async def test_a_missing_cover_does_not_stop_it(self):
        self.cover.side_effect = ValueError("no picture")
        await self._second()
        self.assertEqual(await self._second(), b"video 1")
        self.assertEqual(self.cover.await_count, 1)

    async def test_first_page_has_the_shape_of_the_notification(self):
        page = render.jpeg(Image.new("RGB", (1280, 880)))
        with Image.open(BytesIO(await self.follow.async_page(page))) as image:
            self.assertEqual(image.size, (1280, 880))
        self.state = None
        self.assertEqual(await self.follow.async_page(page), page)
