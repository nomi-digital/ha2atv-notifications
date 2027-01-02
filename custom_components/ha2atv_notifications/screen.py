"""Keeps the current picture and rings the doorbell."""

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import asdict, replace
from datetime import datetime, time
import logging
import os
from pathlib import Path
import shlex
import shutil
from typing import Any

from homeassistant.components.ffmpeg import get_ffmpeg_manager
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import CALLBACK_TYPE, Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.uuid import random_uuid_hex

from .alert_queue import Alert, AlertQueue, saved_alert
from .automations import automation_category
from .camera_picture import async_camera_picture, async_smaller
from .categories import Categories
from .const import (
    CAMERA_TIMEOUT_SECONDS,
    CLIP_TIMEOUT_SECONDS,
    CONF_BACKGROUND,
    CONF_DETAILS,
    CONF_DOOR_NOTE,
    CONF_DOOR_NOTE_TEXT,
    CONF_ICON_COLOR,
    CONF_ICON_SIZE,
    CONF_KEEP_COPY,
    CONF_QUIET_AFTER,
    CONF_QUIET_FROM,
    CONF_QUIET_HOURS,
    CONF_QUIET_UNTIL,
    CONF_SHOW_NOTIFICATIONS,
    CONF_SHOW_SIGN_INS,
    CONF_TEXT_SIZE,
    CONF_TIME,
    DETAILS_OFF,
    DETAILS_OPENED,
    DOMAIN,
    HISTORY_TIMEOUT_SECONDS,
    KEEP_WAITING_SECONDS,
    MAX_MESSAGE_LENGTH,
    MAX_TITLE_LENGTH,
    MAX_WAITING,
    POPUP_SECONDS,
    QUIET_AFTER_LIST,
    QUIET_AFTER_NONE,
    QUIET_TIMES,
    READING_SECONDS,
    SUBENTRY_APPLE_TV,
    TWELVE_HOUR_COUNTRIES,
)
from .emoji import PREFIX, split_emoji
from .graph import Graph
from .notifications import async_follow_notifications, async_keep_copy
from .pages import draw
from .pictures import (
    async_entity_picture,
    read_picture,
    remove_pictures,
    small_picture,
)
from .live import Live, LiveValues
from .playing import Playing
from .quiet import Held, is_quiet, together
from .render import Look, make_look
from .repeats import Repeats
from .sensor_history import async_graph, clock_time
from .sharpness import Sharpness
from .video_watch import Clip, VideoWatch
from .words import DOOR_NOTE, words

_LOGGER = logging.getLogger(__name__)

URGENT_ICON = "mdi:alert"
_ART_FOLDER = "pictures"
_MOST_ART = 10  # As many as an opened list has room for.

type AlertsConfigEntry = ConfigEntry[AlertScreen]


def storage_folder(hass: HomeAssistant, tv_id: str | None = None) -> Path:
    """Return where the picture is kept. It is not reachable from a browser."""
    folder = Path(hass.config.path(".storage", DOMAIN))
    return folder / tv_id if tv_id else folder


def _art_folder(hass: HomeAssistant) -> Path:
    """Return where pictures that show in place of an icon are kept."""
    return storage_folder(hass) / _ART_FOLDER


def waiting_store(
    hass: HomeAssistant, tv_id: str | None = None
) -> Store[list[dict[str, Any]]]:
    """Return where alerts that have not been shown yet are kept."""
    name = f"{DOMAIN}.waiting"
    return Store(hass, 1, f"{name}.{tv_id}" if tv_id else name, private=True)


def categories_store(hass: HomeAssistant) -> Store[dict[str, dict[str, Any]]]:
    """Return where the categories and their switches are kept."""
    return Store(hass, 1, f"{DOMAIN}.categories", private=True)


def held_store(hass: HomeAssistant) -> Store[list[dict[str, Any]]]:
    """Return where alerts held during quiet hours are kept."""
    return Store(hass, 1, f"{DOMAIN}.held", private=True)


def _replace(path: Path, data: bytes) -> None:
    # Messages can be private, so only Home Assistant's own user may read them.
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    with open(new, "wb", opener=lambda name, flags: os.open(name, flags, 0o600)) as file:
        file.write(data)
    new.replace(path)


def _remove_old_videos(folder: Path) -> None:
    """Remove the videos that versions up to 1.1.0 left behind, with words in them."""
    for name in ("alert.mp4", "alert.new.mp4"):
        (folder / name).unlink(missing_ok=True)


class Doorbell:
    """One pretend doorbell: its picture, its bell and what waits to be shown.

    The first one is for every Apple TV. The others are each for one Apple TV.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: AlertsConfigEntry,
        look: Callable[[], Look],
        details: Callable[[], str],
        graph: Callable[[Alert], Awaitable[Graph | None]],
        pictures: dict[str, asyncio.Task[bytes | None]],
        art: Callable[[list[Alert]], Awaitable[dict[str, bytes]]],
        blocked: Callable[[], bool],
        freed: Callable[[], None],
        repeats: Repeats,
        tv: ConfigSubentry | None = None,
    ) -> None:
        """Set up the doorbell."""
        self.hass = hass
        self.entry = entry
        self.tv_id = tv.subentry_id if tv else None
        self.title = tv.title if tv else ""
        self.name = f"HA2ATV {tv.title}" if tv else "HA2ATV Virtual Doorbell"
        self.key = self.tv_id or entry.entry_id
        self.image: bytes | None = None
        self._first: Alert | None = None
        self.on_picture: CALLBACK_TYPE | None = None
        self.on_ring: Callable[[list[Alert]], None] | None = None
        folder = storage_folder(hass, self.tv_id)
        self._picture = folder / "alert.jpg"
        self._drawing = asyncio.Lock()
        self._look = look
        self._sharpness = Sharpness()
        self._details = details
        self._graph = graph
        self._pictures = pictures
        self._art = art
        self._store = waiting_store(hass, self.tv_id)
        self._repeats = repeats
        # What this doorbell showed and will show again, and which of it was last.
        self._repeating: list[Alert] = []
        self._last_shown: list[Alert] = []
        self._watch = VideoWatch(hass, self._video_opened)
        self.queue = AlertQueue(
            self._async_show, self._call_later, self._run, blocked, freed, self._quiet
        )

    async def async_start(self, first: Alert) -> None:
        """Draw the picture shown between alerts, and bring back what was waiting."""
        self._first = first
        await self.hass.async_add_executor_job(
            _remove_old_videos, self._picture.parent
        )
        await self._async_draw([first])
        oldest = dt_util.utcnow().timestamp() - KEEP_WAITING_SECONDS
        saved = [saved_alert(alert) for alert in await self._store.async_load() or []]
        kept = [alert for alert in saved if alert.sent > oldest]
        for alert in kept:
            if alert.repeat:
                age = dt_util.utcnow().timestamp() - alert.sent
                self._repeats.add(alert, age=max(age, 0))
        self.queue.restore(kept)
        await self._watch.async_start()

    async def async_stop(self) -> None:
        """Wait for a picture still being made, and stop following the videos."""
        await self.async_drawn()
        await self._watch.async_stop()

    async def async_add(self, alert: Alert) -> None:
        """Show an alert, now or once the current one is over."""
        self._save_waiting()
        await self.queue.async_add(alert)

    async def async_drawn(self) -> None:
        """Wait for a picture still being made."""
        async with self._drawing:
            pass

    async def async_save(self) -> None:
        """Keep what was not shown, also what arrives while this is being written."""
        saved = None
        while saved != (waiting := self._waiting()):
            await self._store.async_save(waiting)
            saved = waiting

    def _waiting(self) -> list[dict[str, Any]]:
        waiting = self.queue.waiting
        again = [alert for alert in self._repeating if alert not in waiting]
        return [
            # Without what is empty, an earlier version can still read these.
            {key: value for key, value in asdict(alert).items() if value is not None}
            for alert in (*again, *waiting)
        ]

    @property
    def held(self) -> list[Alert]:
        """Return the alerts that will show, or show again."""
        return [*self._repeating, *self.queue.waiting]

    @callback
    def _save_waiting(self) -> None:
        # Home Assistant also writes this when it stops within the delay.
        self._store.async_delay_save(self._waiting, 1)

    @property
    def stream_source(self) -> str:
        """Return what HomeKit plays when someone opens the camera.

        Home Assistant sets HomeKit cameras up to pass video through unchanged, so
        this has to be real H.264 video. The picture alone is only a fallback.
        """
        if source := self._watch.source(report=bool(self._last_shown)):
            return source
        return f"-re -loop 1 -framerate 5 -i {shlex.quote(str(self._picture))}"

    def follow_size(self, entity_id: str) -> None:
        """Notice when Apple TV opens the video of this camera full screen."""
        self._watch.follow_size(entity_id)

    def _quiet(self) -> None:
        if not self._last_shown:  # One that repeats stays for who opens the camera.
            self._run(self._async_clear())

    def _video_opened(self) -> Callable[[], None]:
        """Return what to do once someone has seen the video that starts now."""
        shown = list(self._last_shown)

        def _seen() -> None:
            for alert in shown:
                self._repeats.stop(alert)

        return _seen

    def _show_again(self, alert: Alert) -> Callable[[], None]:
        return lambda: self._run(self._async_show_again(alert))

    async def _async_show_again(self, alert: Alert) -> None:
        if alert not in self._repeats:  # Closed since the timer ran out.
            return
        try:
            await self.async_add(alert)
        except Exception:
            _LOGGER.exception("Could not show an urgent notification again")
        if alert not in (*self.queue.waiting, *self._last_shown):
            # There was no room, or it could not be drawn, so try once more later.
            self._repeats.shown(alert, self._show_again(alert))

    def forget(self, alert: Alert, closed: bool) -> None:
        """Do not show an alert again. One not shown yet still shows, unless closed."""
        if closed:
            self.queue.drop(alert)
        if alert in self._repeating:
            self._repeating.remove(alert)
        if alert in self._last_shown:
            self._last_shown.remove(alert)
            if not self._last_shown and not self.queue.busy:
                self._quiet()
        self._save_waiting()

    async def _async_clear(self) -> None:
        """Take an alert out of the camera, which everyone in Apple Home can open."""
        try:
            await self._async_draw([self._first], unless=lambda: self.queue.busy)
        except Exception:
            _LOGGER.exception("Could not clear the last alert")
            return
        if self.on_picture and not self.queue.busy:
            self.on_picture()

    def _call_later(self, over: Callable[[], None]) -> Callable[[], None]:
        latest = self.hass.loop.time() + POPUP_SECONDS + READING_SECONDS

        @callback
        def _over(_now: object) -> None:
            nonlocal cancel
            if self._watch.reading and self.hass.loop.time() < latest:
                cancel = async_call_later(self.hass, 2, _over)
            else:
                over()

        cancel = async_call_later(self.hass, POPUP_SECONDS, _over)
        return lambda: cancel()

    def _run(self, work: Awaitable[None]) -> None:
        self.entry.async_create_background_task(self.hass, work, f"{DOMAIN} next alert")

    async def _async_show(self, alerts: list[Alert]) -> int:
        # One stopped while its camera answered is no longer in the queue.
        shown = await self._async_draw(
            alerts, unless=lambda: alerts[0] not in self.queue.waiting
        )
        if not shown or self.queue.stopped:
            return 0
        first_time = [alert for alert in alerts[:shown] if alert not in self._repeating]
        self._last_shown = [alert for alert in alerts[:shown] if alert in self._repeats]
        for alert in self._last_shown:
            if alert not in self._repeating:
                self._repeating.append(alert)
            self._repeats.shown(alert, self._show_again(alert))
        self._save_waiting()
        # Apple TV asks for the picture as soon as the bell rings, so it goes first.
        if self.on_picture:
            self.on_picture()
        if self.on_ring:
            self.on_ring(first_time)
        return shown

    async def _async_draw(
        self, alerts: list[Alert], unless: Callable[[], bool] = lambda: False
    ) -> int:
        picture = None
        if taking := self._pictures.get(alerts[0].picture or ""):
            await asyncio.wait({taking})  # This has a time limit of its own.
            picture = None if taking.cancelled() else taking.result()
        graph = None
        if alerts[0].graph and self._details() != DETAILS_OFF:
            graph = await self._graph(alerts[0])
        art = await self._art(alerts)
        look = replace(self._look(), sharp=self._sharpness.now)
        live = None if picture else self._live(alerts[0], look, graph, art)
        async with self._drawing:
            # A new alert may have come while this waited for its turn.
            if unless() or self.queue.stopped:
                return 0
            image, shown, page = await self.hass.async_add_executor_job(
                draw,
                alerts,
                look,
                self._details(),
                picture,
                words(self.hass.config.language)["more"],
                graph,
                art,
            )
            if shown > 1 or not page:
                live = None
            if live and page:
                live.sharpness = lambda: self._sharpness.now
                page = await live.async_page(page)
            small, large = await asyncio.gather(
                self._async_make_clip(image),
                self._async_make_page(page) if page else asyncio.sleep(0),
            )
            # It may have been stopped while its video was made.
            if unless() or self.queue.stopped:
                return 0
            await self.hass.async_add_executor_job(_replace, self._picture, image)
            self.image = image
            self._watch.clip = (
                Clip(small, large, live and live.clip) if small else None
            )
        return shown

    def _live(
        self, alert: Alert, look: Look, graph: Graph | None, art: dict[str, bytes]
    ) -> Live | None:
        """Return what keeps the opened notification up to date, if anything can."""
        if self._details() == DETAILS_OFF:
            alert = replace(alert, details=None, graph=None)
        common = (self._async_make_page, self._run)
        if alert.player and not graph and not alert.details:
            return Playing(self.hass, look, *common, alert.player)
        if graph or alert.live_open or (alert.live and alert.details):
            return LiveValues(
                self.hass, look, *common, alert, graph, self._graph, art
            )
        return None

    async def _async_make_page(self, page: bytes) -> bytes | None:
        """Turn a page into one second of video, and note how long that took."""
        start = self.hass.loop.time()
        video = await self._async_make_clip(page)
        self._sharpness.took(self.hass.loop.time() - start)
        return video

    async def _async_make_clip(self, image: bytes) -> bytes | None:
        """Turn a picture into one second of video for the live view.

        HomeKit only gets what is inside the video. An MP4 file keeps what a player
        needs to decode H.264 outside it, so Apple TV could not play one.
        """
        options = [
            *("-v", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-i", "pipe:0"),
            *("-vf", "loop=loop=9:size=1,setpts=N/10/TB", "-r", "10", "-an"),
            *("-c:v", "libx264", "-preset", "ultrafast", "-tune", "stillimage"),
            *("-profile:v", "baseline", "-pix_fmt", "yuv420p", "-g", "10"),
            *("-f", "mpegts", "pipe:1"),
        ]
        process = None
        try:
            process = await asyncio.create_subprocess_exec(
                get_ffmpeg_manager(self.hass).binary,
                *options,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            async with asyncio.timeout(CLIP_TIMEOUT_SECONDS):
                video, error = await process.communicate(image)
            if process.returncode or not video:
                raise OSError(error.decode(errors="replace").strip()[-300:])
        except (HomeAssistantError, OSError, TimeoutError, ValueError) as err:
            # The pop-up only needs the picture, so ring anyway.
            _LOGGER.warning("The live view may not work for this alert: %r", err)
            return None
        finally:
            if process is not None and process.returncode is None:
                process.kill()
                await process.wait()
        return video


class AlertScreen:
    """Decides what the pretend doorbells show."""

    def __init__(self, hass: HomeAssistant, entry: AlertsConfigEntry) -> None:
        """Set up the screen."""
        self.hass = hass
        self.entry = entry
        self.repeats = Repeats(self._later, self._stopped_repeating)
        # Camera pictures of the alerts still to be shown, the oldest first.
        self._pictures: dict[str, asyncio.Task[bytes | None]] = {}
        # Pictures in place of icons that are on their way, and alerts on their way to a
        # doorbell, whose pictures must stay.
        self._taking_art: dict[str, asyncio.Task[bytes | None]] = {}
        self._sending: list[Alert] = []
        self._art_keys: set[str] = set()
        self._art_files = asyncio.Lock()
        self.main = Doorbell(
            hass,
            entry,
            self._look,
            self._details,
            self._async_graph,
            self._pictures,
            self._async_art,
            self._any_tv_busy,
            self._go_on,
            self.repeats,
        )
        self.tvs = {
            tv.subentry_id: Doorbell(
                hass,
                entry,
                self._look,
                self._details,
                self._async_graph,
                self._pictures,
                self._async_art,
                self._main_busy,
                self._go_on,
                self.repeats,
                tv,
            )
            for tv in entry.subentries.values()
            if tv.subentry_type == SUBENTRY_APPLE_TV
        }
        self._categories_store = categories_store(hass)
        self.categories = Categories(lambda: dt_util.now().toordinal())
        self._held_store = held_store(hass)
        self._held = Held()
        self._quiet_times: tuple[object, ...] = ()
        self._cancel_quiet: CALLBACK_TYPE | None = None
        self._started = False
        self._early: list[tuple[Alert, Context | None]] = []

    async def async_start(self) -> None:
        """Draw the first pictures and follow Home Assistant's notifications."""
        # First, so that nothing added while the rest loads is missed.
        self.entry.async_on_unload(
            async_follow_notifications(
                self.hass,
                self._show_notification,
                lambda: (
                    self.entry.options.get(CONF_SHOW_NOTIFICATIONS, True)
                    and self.entry.options.get(CONF_SHOW_SIGN_INS, True)
                ),
            )
        )
        first = Alert(self.words["first"], self.words["first_title"])
        for doorbell in self.doorbells:
            await doorbell.async_start(first)
        self.categories.load(await self._categories_store.async_load() or {})
        self._held.load(await self._held_store.async_load() or [])
        await self._async_remove_art()
        self.follow_quiet_hours()

        @callback
        def _resume(_hass: HomeAssistant) -> None:
            self._started = True
            for doorbell in self.doorbells:
                doorbell.queue.resume()
            early, self._early = self._early, []
            for alert, context in early:
                self._show_notification(alert, context)
            self._show_held()

        # HomeKit only listens for the bell once Home Assistant has started.
        self.entry.async_on_unload(async_at_started(self.hass, _resume))

    @property
    def doorbells(self) -> list[Doorbell]:
        """Return the doorbell for every Apple TV, then those for one each."""
        return [self.main, *self.tvs.values()]

    # Every Apple TV shows the main doorbell, so its pop-ups and those of a single
    # Apple TV take turns. Two different Apple TVs do not wait for each other.
    def _any_tv_busy(self) -> bool:
        return any(tv.queue.busy for tv in self.tvs.values())

    def _main_busy(self) -> bool:
        return self.main.queue.busy

    def _go_on(self) -> None:
        self._drop_pictures()
        for doorbell in self.doorbells:
            doorbell.queue.go_on()

    def _later(self, seconds: float, then: Callable[[], None]) -> Callable[[], None]:
        @callback
        def _then(_now: object) -> None:
            then()

        return async_call_later(self.hass, seconds, _then)

    def _stopped_repeating(self, alert: Alert, closed: bool) -> None:
        for doorbell in self.doorbells:
            doorbell.forget(alert, closed)

    async def async_send(
        self,
        alert: Alert,
        *,
        keep_copy: bool = True,
        category: str | None = None,
        context: Context | None = None,
        tvs: Iterable[str] = (),
        camera: str | None = None,
        picture: str | None = None,
        hold: bool = True,
    ) -> None:
        """Show an alert on every Apple TV, or only on those in `tvs`.

        It shows at once, or when the pop-up now on screen is over.

        An alert whose category is off only leaves a copy. Without a category of its
        own, an alert has the one its automation has in Home Assistant.

        In quiet hours, one that is not urgent waits until they are over, if `hold`.
        A song does not show at all then.

        `picture` is an entity whose picture shows in place of the icon.
        """
        # A song is only news while it plays, so it leaves no copy and is not held.
        song = self._is_song(alert, picture)
        if keep_copy and not song and self.entry.options.get(CONF_KEEP_COPY, True):
            text = "\n\n".join(part for part in (alert.message, alert.details) if part)
            async_keep_copy(self.hass, text, alert.title or self.words["new"])
        source = None
        if not (category and category.strip()):
            found = automation_category(self.hass, context)
            category, source = found or (None, None)
        if category:
            wanted, changed = self.categories.use(category, source)
            if changed:
                self._categories_store.async_delay_save(self.categories.data, 1)
            if not wanted:
                return
        sent = dt_util.utcnow().timestamp()
        alert = _with_icon(alert)
        alert = replace(
            alert,
            message=alert.message[:MAX_MESSAGE_LENGTH],
            details=alert.details and alert.details[:MAX_MESSAGE_LENGTH],
            title=alert.title and alert.title[:MAX_TITLE_LENGTH],
            time=alert.time or self._time_now(),
            sent=sent,
        )
        chosen = [self.tvs[tv] for tv in dict.fromkeys(tvs)] or [self.main]
        if hold and not alert.urgent and self._quiet_now():
            if self._list_after and not song:
                self._hold(self._with_art(alert, picture), chosen)
            return
        alert = self._with_art(alert, picture)
        if camera and self._details() != DETAILS_OFF:
            alert = replace(alert, picture=self._take_picture(camera))
        if alert.repeat:
            where = frozenset(doorbell.key for doorbell in chosen)
            self.repeats.add(alert, (alert.title, alert.message, where))
        self._sending.append(alert)
        left = len(chosen)
        # An automation that stops meanwhile must not leave the alert half shown.
        adding = [
            self.hass.async_create_task(doorbell.async_add(alert), f"{DOMAIN} add")
            for doorbell in chosen
        ]

        @callback
        def _added(task: asyncio.Task[None]) -> None:
            nonlocal left
            left -= 1
            if not left:
                self._sending.remove(alert)
            self._drop_pictures()
            # Nobody is left to hear of it if the automation stopped.
            if sending.cancelled() and not task.cancelled() and task.exception():
                _LOGGER.error("Could not show a notification: %r", task.exception())

        for one in adding:
            one.add_done_callback(_added)
        sending = asyncio.shield(asyncio.gather(*adding))
        await sending

    def _quiet_option(self, name: str) -> time:
        return time.fromisoformat(self.entry.options.get(name, QUIET_TIMES[name]))

    def _quiet_now(self) -> bool:
        return self.entry.options.get(CONF_QUIET_HOURS, False) and is_quiet(
            dt_util.now().time(),
            self._quiet_option(CONF_QUIET_FROM),
            self._quiet_option(CONF_QUIET_UNTIL),
        )

    @property
    def _list_after(self) -> bool:
        after = self.entry.options.get(CONF_QUIET_AFTER, QUIET_AFTER_LIST)
        return after != QUIET_AFTER_NONE

    @callback
    def _hold(self, alert: Alert, doorbells: list[Doorbell]) -> None:
        added = [self._held.add(doorbell.key, alert) for doorbell in doorbells]
        if any(added):
            self._held_store.async_delay_save(self._held.data, 1)
        if not all(added):
            _LOGGER.warning("Too many notifications in quiet hours, so some will not show")
            self._drop_pictures()

    @callback
    def follow_quiet_hours(self) -> None:
        """Show what is held when quiet hours end, also if that is now."""
        on = self.entry.options.get(CONF_QUIET_HOURS, False)
        until = self._quiet_option(CONF_QUIET_UNTIL)
        if (times := (on, until)) != self._quiet_times:
            self.stop_quiet_hours()
            self._quiet_times = times
            if on:
                self._cancel_quiet = async_track_time_change(
                    self.hass, self._quiet_hours_over, until.hour, until.minute, 0
                )
        self._show_held()

    @callback
    def stop_quiet_hours(self) -> None:
        """Stop waiting for the end of quiet hours."""
        if self._cancel_quiet:
            self._cancel_quiet()
            self._cancel_quiet = None
        self._quiet_times = ()

    @callback
    def _quiet_hours_over(self, _now: datetime) -> None:
        self._show_held()

    @callback
    def _show_held(self) -> None:
        if not self._held or not self._started or self._quiet_now():
            return
        held = self._held.take()
        # Each doorbell saves its own within a second. Later than that, a power cut in
        # between shows them twice rather than never.
        self._held_store.async_delay_save(self._held.data, 5)
        if not self._list_after:
            self._drop_pictures()
            return
        now = dt_util.utcnow().timestamp()
        words = self.words
        for doorbell in self.doorbells:
            if alerts := held.get(doorbell.key):
                alert = together(alerts, words["quiet_hours"], words["held"], now)
                self._sending.append(alert)
                self._run(self._async_show_held(doorbell, alert))

    async def _async_show_held(self, doorbell: Doorbell, alert: Alert) -> None:
        try:
            await doorbell.async_add(alert)
        except Exception:
            _LOGGER.exception("Could not show the notifications from quiet hours")
        finally:
            self._sending.remove(alert)
            self._drop_pictures()

    async def _async_graph(self, alert: Alert) -> Graph | None:
        """Return the graph of an alert. Its words matter more, so they never wait long."""
        try:
            async with asyncio.timeout(HISTORY_TIMEOUT_SECONDS):
                return await async_graph(
                    self.hass,
                    alert,
                    self._clock() or self._country_clock(),
                    self.words["peak"],
                    self.words["decimal"] == ",",
                )
        except Exception as err:
            _LOGGER.warning("No graph of %s: %r", alert.graph, err)
            return None

    def _take_picture(self, camera: str) -> str:
        """Start taking a picture, and return the key to find it with.

        The alert takes its place in the queue meanwhile, so a slow camera changes
        neither the order nor what stops it.
        """
        key = random_uuid_hex()
        self._pictures[key] = self.entry.async_create_background_task(
            self.hass, self._async_take_picture(camera), f"{DOMAIN} picture"
        )
        return key

    @callback
    def _drop_pictures(self) -> None:
        """Forget the pictures of alerts that will not show, or not again."""
        held = [alert for doorbell in self.doorbells for alert in doorbell.held]
        kept = {alert.picture for alert in (*held, *self._sending)}
        for key in self._pictures.keys() - kept:
            self._pictures.pop(key).cancel()
        art = self._kept_art()
        if gone := self._art_keys - art:
            self._art_keys -= gone
            for key in self._taking_art.keys() & gone:
                self._taking_art.pop(key).cancel()
            self._run(self._async_remove_art())

    def _kept_art(self) -> set[str]:
        """Return the keys of the pictures that will show in place of an icon."""
        held = [alert for doorbell in self.doorbells for alert in doorbell.held]
        every = (*held, *self._sending, *self._held.alerts)
        return {
            one.art for alert in every for one in (alert, *(alert.others or ())) if one.art
        }

    async def _async_remove_art(self) -> None:
        """Remove the files of pictures that will not show."""
        async with self._art_files:
            self._art_keys |= (kept := self._kept_art())
            await self.hass.async_add_executor_job(
                remove_pictures, _art_folder(self.hass), kept
            )

    @callback
    def _is_song(self, alert: Alert, entity_id: str | None) -> bool:
        """Return whether an alert only tells what a music player plays."""
        if not (entity_id and entity_id.startswith("media_player.") and alert.title):
            return False
        if alert.details or alert.graph or alert.urgent:
            return False
        state = self.hass.states.get(entity_id)
        song = state and state.attributes.get("media_title")
        return bool(song) and str(song).strip().casefold() == alert.title.strip().casefold()

    @callback
    def _with_art(self, alert: Alert, entity_id: str | None) -> Alert:
        """Return the alert with the picture of an entity, which is on its way."""
        if not entity_id:
            return alert
        key = random_uuid_hex()
        self._art_keys.add(key)
        self._taking_art[key] = self.entry.async_create_background_task(
            self.hass, self._async_take_art(key, entity_id), f"{DOMAIN} picture"
        )
        # Other messages keep their own words when they are opened.
        state = self.hass.states.get(entity_id)
        song = state and state.attributes.get("media_title")
        words = f"{alert.title}\n{alert.message}".casefold()
        follows = entity_id.startswith("media_player.") and song
        player = entity_id if follows and str(song).casefold() in words else None
        return replace(alert, art=key, player=player)

    async def _async_take_art(self, key: str, entity_id: str) -> bytes | None:
        try:
            async with asyncio.timeout(CAMERA_TIMEOUT_SECONDS):
                data = await async_entity_picture(self.hass, entity_id)
            data = await self.hass.async_add_executor_job(small_picture, data)
        except Exception as err:  # The words matter more.
            _LOGGER.warning("No picture of %s: %r", entity_id, err)
            return None
        # Kept for after quiet hours and restarts, when it may no longer be there.
        async with self._art_files:
            if key in self._art_keys:
                try:
                    await self.hass.async_add_executor_job(
                        _replace, _art_folder(self.hass) / key, data
                    )
                except OSError as err:
                    _LOGGER.warning("Could not keep a picture: %r", err)
        return data

    async def _async_art(self, alerts: list[Alert]) -> dict[str, bytes]:
        """Return the pictures that alerts about to show have in place of an icon."""
        several = alerts[0].others or alerts
        found = {}
        for key in dict.fromkeys(alert.art for alert in several[:_MOST_ART] if alert.art):
            data = None
            if taking := self._taking_art.get(key):
                await asyncio.wait({taking})  # This has a time limit of its own.
                data = None if taking.cancelled() else taking.result()
            else:
                data = await self.hass.async_add_executor_job(
                    read_picture, _art_folder(self.hass), key
                )
            if data:
                found[key] = data
        return found

    async def _async_take_picture(self, camera: str) -> bytes | None:
        try:
            async with asyncio.timeout(CAMERA_TIMEOUT_SECONDS):
                data = await async_camera_picture(self.hass, camera)
            return await async_smaller(self.hass, data)
        except Exception as err:  # Cameras fail in many ways, and the words matter more.
            _LOGGER.warning("No picture from %s: %r", camera, err)
            return None

    @callback
    def _show_notification(self, alert: Alert, context: Context | None) -> None:
        """Show what Home Assistant added to its own Notifications, if wanted."""
        if not self.entry.options.get(CONF_SHOW_NOTIFICATIONS, True):
            return
        if not self._started:
            alert = replace(alert, time=self._time_now())
            self._early.append((alert, context))
            del self._early[MAX_WAITING:]
        elif len(self.main.queue.waiting) < MAX_WAITING:
            self._run(self._async_send_notification(alert, context))

    async def _async_send_notification(
        self, alert: Alert, context: Context | None
    ) -> None:
        try:
            await self.async_send(alert, keep_copy=False, context=context)
        except Exception:
            _LOGGER.exception("Could not show a Home Assistant notification")

    async def async_switch_category(self, name: str, on: bool) -> bool:
        """Turn a category on or off; return False if there is no such category."""
        if not self.categories.switch(name, on):
            return False
        await self._categories_store.async_save(self.categories.data())
        return True

    async def async_send_test(
        self, tvs: Iterable[str] = (), *, details: bool = False
    ) -> None:
        """Send a test alert. No copy is kept, as there is nothing to catch up on."""
        test = Alert(self.words["test"], self.words["test_title"])
        await self.async_send(
            self._sample_details() if details else test,
            keep_copy=False,
            tvs=tvs,
            hold=False,
        )

    async def async_preview(self, sample: str) -> bytes:
        """Draw sample alerts with the settings in use, without showing them."""
        if sample == "opened":
            alert = replace(self._sample_details(), time=self._time_now())
            image, _, page = await self.hass.async_add_executor_job(
                draw, [alert], self._look(), DETAILS_OPENED
            )
            return page or image
        # Nothing about doors, as tvOS adds "Someone is at the door" underneath.
        if sample == "list":
            alerts = [
                Alert(self.words["dryer"], icon="mdi:tumble-dryer"),
                Alert(self.words["battery"], icon="mdi:battery-alert"),
                Alert(self.words["bins"], icon="mdi:trash-can"),
            ]
        else:
            alerts = [
                Alert(
                    self.words["washing"], self.words["laundry"], "mdi:washing-machine"
                )
            ]
        now = self._time_now()
        alerts = [replace(alert, time=now) for alert in alerts]
        image, *_ = await self.hass.async_add_executor_job(
            draw, alerts, self._look(), self._details()
        )
        return image

    def _sample_details(self) -> Alert:
        return Alert(
            self.words["batteries"],
            self.words["batteries_title"],
            "mdi:battery-alert",
            details=self.words["batteries_list"],
        )

    @property
    def words(self) -> dict[str, str]:
        """Return the words for the language Home Assistant uses now."""
        return words(self.hass.config.language)

    @property
    def busy(self) -> bool:
        """Return whether a new alert would wait for the one on screen."""
        return self.main.queue.busy or self._any_tv_busy()

    async def async_stop(self) -> None:
        """Show nothing more, and wait for pictures still being made."""
        self.stop_quiet_hours()
        for doorbell in self.doorbells:
            doorbell.queue.stop()
        self.repeats.pause()
        for doorbell in self.doorbells:
            await doorbell.async_stop()

    async def async_save(self) -> None:
        """Keep what was not shown. This comes last, as more may arrive until then."""
        await self._categories_store.async_save(self.categories.data())
        await self._held_store.async_save(self._held.data())
        # Home Assistant's own notifications go to the main one, so it is last.
        for doorbell in reversed(self.doorbells):
            await doorbell.async_save()

    def _details(self) -> str:
        return self.entry.options.get(CONF_DETAILS, DETAILS_OPENED)

    def _look(self) -> Look:
        options = self.entry.options
        note = ""
        if options.get(CONF_DOOR_NOTE, False):
            note = options.get(CONF_DOOR_NOTE_TEXT) or DOOR_NOTE
        return make_look(
            options.get(CONF_TEXT_SIZE, "standard"),
            options.get(CONF_ICON_SIZE, "standard"),
            options.get(CONF_ICON_COLOR, "blue"),
            options.get(CONF_BACKGROUND, "dark"),
            self.words["new"],
            note,
        )

    def _country_clock(self) -> str:
        twelve = self.hass.config.country in TWELVE_HOUR_COUNTRIES
        return "12_hour" if twelve else "24_hour"

    def _clock(self) -> str | None:
        """Return how to write the time, or None if it is off."""
        clock = self.entry.options.get(CONF_TIME, "automatic")
        if clock == "off":
            return None
        return self._country_clock() if clock == "automatic" else clock

    def _time_now(self) -> str | None:
        clock = self._clock()
        return clock_time(dt_util.now(), clock) if clock else None

    def _run(self, work: Awaitable[None]) -> None:
        self.entry.async_create_background_task(self.hass, work, f"{DOMAIN} notification")


def _with_icon(alert: Alert) -> Alert:
    """Return the alert with the emoji it starts with as its icon, if it has no other."""
    if not alert.icon:
        emoji, rest = split_emoji(alert.title or alert.message)
        if emoji and alert.title:
            return replace(alert, icon=PREFIX + emoji, title=rest or None)
        if emoji:
            return replace(alert, icon=PREFIX + emoji, message=rest)
        if alert.urgent:
            return replace(alert, icon=URGENT_ICON)
    return alert


def kept_tvs(hass: HomeAssistant) -> list[str]:
    """Return the ids of the Apple TVs that have a stored picture."""
    folder = storage_folder(hass)
    if not folder.is_dir():
        return []
    return [
        path.name
        for path in folder.iterdir()
        if path.is_dir() and path.name != _ART_FOLDER
    ]


def remove_files(hass: HomeAssistant, tv_id: str | None = None) -> None:
    """Delete the stored pictures and clips, or only those of one Apple TV."""
    shutil.rmtree(storage_folder(hass, tv_id), ignore_errors=True)
