"""HA2ATV Notifications: shows Home Assistant messages on Apple TV as a doorbell pop-up."""

from datetime import timedelta
import logging

import probatio

from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components.homekit.const import DOMAIN as HOMEKIT_DOMAIN
from homeassistant.components.homekit.util import async_find_next_available_port
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_ENTITY_ID, CONF_ICON, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import (
    ServiceValidationError,
    Unauthorized,
    UnknownUser,
)
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
)
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .alert_queue import Alert
from .automations import async_follow_automations
from .const import (
    CONF_ADD_TO_HOME,
    CONF_HOMEKIT_ENTRY_ID,
    CONF_TV_HOMEKIT_ENTRY_IDS,
    DOMAIN,
    HOMEKIT_FIRST_PORT,
)
from .page import async_add_page, async_setup_page, remove_page
from .render import TILE_COLORS
from .screen import (
    AlertsConfigEntry,
    AlertScreen,
    Doorbell,
    categories_store,
    held_store,
    kept_tvs,
    remove_files,
    waiting_store,
)

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BUTTON, Platform.CAMERA, Platform.EVENT, Platform.NOTIFY]

SERVICE_SEND = "send"
SERVICE_STOP_REPEATING = "stop_repeating"
ATTR_MESSAGE = "message"
ATTR_TITLE = "title"
ATTR_COLOR = "color"
ATTR_CATEGORY = "category"
ATTR_APPLE_TV = "apple_tv"
ATTR_URGENT = "urgent"
ATTR_REPEAT = "repeat"
ATTR_DETAILS = "details"
ATTR_CAMERA = "camera"
ATTR_PICTURE = "picture"
ATTR_LIVE = "live"
ATTR_LIVE_OPEN = "live_open"
ATTR_LIVE_CLOSED = "live_closed"
ATTR_GRAPH = "graph"
ATTR_GRAPH_LENGTH = "graph_length"
URGENT_COLOR = "red"
SHORTEST_GRAPH = timedelta(minutes=1)
LONGEST_GRAPH = timedelta(days=1)
SEND_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_MESSAGE): cv.string,
        probatio.Optional(ATTR_TITLE): cv.string,
        probatio.Optional(ATTR_COLOR): probatio.In(TILE_COLORS),
        probatio.Optional(CONF_ICON): cv.icon,
        probatio.Optional(ATTR_CATEGORY): cv.string,
        probatio.Optional(ATTR_APPLE_TV): probatio.All(cv.ensure_list, [cv.string]),
        probatio.Optional(ATTR_URGENT, default=False): cv.boolean,
        probatio.Optional(ATTR_REPEAT, default=False): cv.boolean,
        probatio.Optional(ATTR_DETAILS): cv.string,
        probatio.Optional(ATTR_CAMERA): cv.entity_domain(["camera", "image"]),
        probatio.Optional(ATTR_PICTURE): cv.entity_domain(
            ["image", "media_player", "person"]
        ),
        probatio.Optional(ATTR_LIVE): {cv.string: cv.entity_domain("sensor")},
        probatio.Optional(ATTR_LIVE_OPEN): cv.entity_id,
        probatio.Optional(ATTR_LIVE_CLOSED): cv.string,
        probatio.Optional(ATTR_GRAPH): cv.entity_domain("sensor"),
        probatio.Optional(ATTR_GRAPH_LENGTH, default=LONGEST_GRAPH): probatio.All(
            cv.time_period, probatio.Clamp(min=SHORTEST_GRAPH, max=LONGEST_GRAPH)
        ),
    }
)
STOP_REPEATING_SCHEMA = probatio.Schema({probatio.Optional(ATTR_TITLE): cv.string})


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Add the action that sends an alert with an icon."""

    async def _async_send(call: ServiceCall) -> None:
        repeat = call.data[ATTR_REPEAT]
        urgent = call.data[ATTR_URGENT] or repeat  # Only urgent ones repeat.
        camera = call.data.get(ATTR_CAMERA)
        picture = call.data.get(ATTR_PICTURE)
        graph = call.data.get(ATTR_GRAPH)
        live = call.data.get(ATTR_LIVE) or {}
        live_open = call.data.get(ATTR_LIVE_OPEN)
        await _async_check_may_see(hass, call, camera, picture, graph, live_open, *live.values())
        now = dt_util.utcnow()
        entries: list[AlertsConfigEntry] = hass.config_entries.async_entries(DOMAIN)
        for entry in entries:
            if entry.state is ConfigEntryState.LOADED:
                await entry.runtime_data.async_send(
                    Alert(
                        call.data[ATTR_MESSAGE],
                        call.data.get(ATTR_TITLE),
                        call.data.get(CONF_ICON),
                        color=URGENT_COLOR if urgent else call.data.get(ATTR_COLOR),
                        urgent=urgent,
                        repeat=repeat,
                        details=call.data.get(ATTR_DETAILS),
                        live=tuple(live.items()) or None,
                        live_open=live_open,
                        live_closed=call.data.get(ATTR_LIVE_CLOSED),
                        graph=graph,
                        graph_from=(now - call.data[ATTR_GRAPH_LENGTH]).timestamp(),
                        graph_to=now.timestamp(),
                    ),
                    category=call.data.get(ATTR_CATEGORY),
                    context=call.context,
                    tvs=_chosen_tvs(hass, entry, call.data.get(ATTR_APPLE_TV, [])),
                    camera=camera,
                    picture=picture,
                )
                return
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="not_set_up"
        )

    async def _async_stop_repeating(call: ServiceCall) -> None:
        entries: list[AlertsConfigEntry] = hass.config_entries.async_entries(DOMAIN)
        for entry in entries:
            if entry.state is ConfigEntryState.LOADED:
                entry.runtime_data.repeats.stop_all(call.data.get(ATTR_TITLE))

    async_follow_automations(hass)
    hass.services.async_register(DOMAIN, SERVICE_SEND, _async_send, SEND_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_STOP_REPEATING, _async_stop_repeating, STOP_REPEATING_SCHEMA
    )
    await async_setup_page(hass)
    return True


async def _async_check_may_see(
    hass: HomeAssistant, call: ServiceCall, *entity_ids: str | None
) -> None:
    """Refuse an entity that the person who runs the action may not see."""
    wanted = [entity_id for entity_id in entity_ids if entity_id]
    if not wanted or call.context.user_id is None:
        return
    user = await hass.auth.async_get_user(call.context.user_id)
    if user is None:
        raise UnknownUser(context=call.context, entity_id=wanted[0])
    for entity_id in wanted:
        if not user.permissions.check_entity(entity_id, POLICY_READ):
            raise Unauthorized(
                context=call.context, entity_id=entity_id, permission=POLICY_READ
            )


def _chosen_tvs(
    hass: HomeAssistant, entry: AlertsConfigEntry, wanted: list[str]
) -> list[str]:
    """Return the ids of Apple TVs given by name, or as chosen in the editor."""
    devices = dr.async_get(hass)
    tvs = entry.runtime_data.tvs
    names = {doorbell.title.casefold(): tv for tv, doorbell in tvs.items()}
    chosen = []
    for one in wanted:
        tv = names.get(one.strip().casefold())
        if tv is None and (device := devices.async_get(one)) is not None:
            keys = {key for domain, key, *_ in device.identifiers if domain == DOMAIN}
            tv = next(iter(keys & tvs.keys()), None)
        if tv is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="no_such_tv",
                translation_placeholders={"name": one},
            )
        chosen.append(tv)
    return chosen


async def async_setup_entry(hass: HomeAssistant, entry: AlertsConfigEntry) -> bool:
    """Set up the pretend doorbells."""
    await _async_forget_removed_tvs(hass, entry)
    screen = AlertScreen(hass, entry)
    await screen.async_start()
    entry.runtime_data = screen
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_add_page(hass)
    entry.async_on_unload(entry.add_update_listener(_async_entry_changed))
    if entry.data.get(CONF_ADD_TO_HOME):
        entry.async_create_task(hass, _async_add_to_home(hass, entry))
    # An Apple TV may have been added while this was starting.
    await _async_entry_changed(hass, entry)
    return True


async def _async_entry_changed(hass: HomeAssistant, entry: AlertsConfigEntry) -> None:
    """Start again when an Apple TV changed, and follow new quiet hours."""
    used = {tv: doorbell.title for tv, doorbell in entry.runtime_data.tvs.items()}
    now = {tv.subentry_id: tv.title for tv in entry.subentries.values()}
    if used != now:
        hass.config_entries.async_schedule_reload(entry.entry_id)
    else:
        entry.runtime_data.follow_quiet_hours()


async def _async_forget_removed_tvs(
    hass: HomeAssistant, entry: AlertsConfigEntry
) -> None:
    """Remove what was kept for Apple TVs that are no longer in the list."""
    homekit = entry.data.get(CONF_TV_HOMEKIT_ENTRY_IDS, {})
    kept = await hass.async_add_executor_job(kept_tvs, hass)
    if not (gone := {*homekit, *kept} - entry.subentries.keys()):
        return
    for tv in gone:
        if tv in homekit and hass.config_entries.async_get_entry(homekit[tv]):
            await hass.config_entries.async_remove(homekit[tv])
        await waiting_store(hass, tv).async_remove()
        await hass.async_add_executor_job(remove_files, hass, tv)
    if homekit.keys() & gone:
        left = {tv: key for tv, key in homekit.items() if tv not in gone}
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_TV_HOMEKIT_ENTRY_IDS: left}
        )


async def async_unload_entry(hass: HomeAssistant, entry: AlertsConfigEntry) -> bool:
    """Take the pretend doorbells away."""
    await entry.runtime_data.async_stop()
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    remove_page(hass)
    await entry.runtime_data.async_save()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: AlertsConfigEntry) -> None:
    """Remove the HomeKit doorbells this integration made, and the stored pictures."""
    tvs = entry.data.get(CONF_TV_HOMEKIT_ENTRY_IDS, {})
    for homekit_id in (entry.data.get(CONF_HOMEKIT_ENTRY_ID), *tvs.values()):
        if homekit_id and hass.config_entries.async_get_entry(homekit_id):
            await hass.config_entries.async_remove(homekit_id)
    for tv in {*tvs, *entry.subentries}:
        await waiting_store(hass, tv).async_remove()
    await waiting_store(hass).async_remove()
    await categories_store(hass).async_remove()
    await held_store(hass).async_remove()
    await hass.async_add_executor_job(remove_files, hass)


async def _async_add_to_home(hass: HomeAssistant, entry: AlertsConfigEntry) -> None:
    """Offer each doorbell to Apple Home once."""
    if CONF_HOMEKIT_ENTRY_ID not in entry.data and (
        homekit_id := await _async_offer(hass, entry.runtime_data.main)
    ):
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_HOMEKIT_ENTRY_ID: homekit_id}
        )
    for tv, doorbell in entry.runtime_data.tvs.items():
        known = entry.data.get(CONF_TV_HOMEKIT_ENTRY_IDS, {})
        if tv not in known and (homekit_id := await _async_offer(hass, doorbell)):
            # Read again, as this may have changed in the meantime.
            known = entry.data.get(CONF_TV_HOMEKIT_ENTRY_IDS, {})
            hass.config_entries.async_update_entry(
                entry,
                data={
                    **entry.data,
                    CONF_TV_HOMEKIT_ENTRY_IDS: {**known, tv: homekit_id},
                },
            )


async def _async_offer(hass: HomeAssistant, doorbell: Doorbell) -> str | None:
    """Have Home Assistant's HomeKit Bridge offer a camera as its own accessory.

    This is the step HomeKit Bridge itself runs for cameras chosen on its setup
    screen. It then shows the pairing QR code as a notification.
    """
    camera_id = er.async_get(hass).async_get_entity_id(
        Platform.CAMERA, DOMAIN, f"{doorbell.key}_camera"
    )
    if camera_id is None or hass.states.get(camera_id) is None:
        _LOGGER.error("The camera is missing, so it was not added to Apple Home")
        return None
    result = await hass.config_entries.flow.async_init(
        HOMEKIT_DOMAIN,
        context={"source": "accessory"},
        data={
            CONF_ENTITY_ID: camera_id,
            CONF_PORT: async_find_next_available_port(hass, HOMEKIT_FIRST_PORT),
        },
    )
    if result["type"] is not FlowResultType.CREATE_ENTRY:
        _LOGGER.error("HomeKit Bridge did not add the camera: %s", result)
        return None
    return result["result"].entry_id
