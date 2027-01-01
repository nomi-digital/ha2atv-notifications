"""The settings page, which shows each choice on a real alert picture."""

from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from typing import Any

import probatio

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.blueprint import Blueprint
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from .connection import async_connection
from .const import (
    CONF_BACKGROUND,
    CONF_DETAILS,
    CONF_DOOR_NOTE,
    CONF_DOOR_NOTE_TEXT,
    CONF_ICON_COLOR,
    CONF_ICON_SIZE,
    CONF_KEEP_COPY,
    CONF_QUIET_AFTER,
    CONF_QUIET_HOURS,
    CONF_SHOW_NOTIFICATIONS,
    CONF_SHOW_SIGN_INS,
    CONF_TEXT_SIZE,
    CONF_TIME,
    DETAILS_IN_NOTIFICATION,
    DETAILS_OFF,
    DETAILS_OPENED,
    DOMAIN,
    MAX_DOOR_NOTE_LENGTH,
    QUIET_AFTER_LIST,
    QUIET_AFTER_NONE,
    QUIET_TIMES,
)
from .ready_made import NAMES, language_of, outdated, ready_made
from .render import BACKGROUNDS, ICON_SIZES, TEXT_SIZES, TILE_COLORS
from .screen import AlertScreen
from .words import DOOR_NOTE

_TIME = r"^([01]\d|2[0-3]):[0-5]\d$"
_FOLDER = Path(__file__).parent / "frontend"
_URL = f"/{DOMAIN}/settings.js"
_FILE = _FOLDER / "settings.js"

# Every setting and its choices. A new setup uses the first, unless NEW says otherwise.
CHOICES: dict[str, list[Any]] = {
    CONF_TEXT_SIZE: list(TEXT_SIZES),
    CONF_ICON_SIZE: list(ICON_SIZES),
    CONF_ICON_COLOR: list(TILE_COLORS),
    CONF_BACKGROUND: list(BACKGROUNDS),
    CONF_TIME: ["automatic", "12_hour", "24_hour", "off"],
    CONF_DOOR_NOTE: [True, False],
    CONF_DETAILS: [DETAILS_OPENED, DETAILS_IN_NOTIFICATION, DETAILS_OFF],
    CONF_SHOW_NOTIFICATIONS: [True, False],
    CONF_SHOW_SIGN_INS: [True, False],
    CONF_KEEP_COPY: [True, False],
    CONF_QUIET_HOURS: [False, True],
    CONF_QUIET_AFTER: [QUIET_AFTER_LIST, QUIET_AFTER_NONE],
}
# The note is on for new setups, which save it, and off for those from before 1.2.
NEW: dict[str, Any] = {CONF_DOOR_NOTE: False}


async def async_setup_page(hass: HomeAssistant) -> None:
    """Serve the page's script and answer its requests."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(_URL, str(_FILE), cache_headers=True)]
    )
    websocket_api.async_register_command(hass, _ws_settings)
    websocket_api.async_register_command(hass, _ws_save)
    websocket_api.async_register_command(hass, _ws_category)
    websocket_api.async_register_command(hass, _ws_preview)
    websocket_api.async_register_command(hass, _ws_test)
    websocket_api.async_register_command(hass, _ws_connection)
    websocket_api.async_register_command(hass, _ws_ready_made)
    websocket_api.async_register_command(hass, _ws_outdated)


async def async_add_page(hass: HomeAssistant) -> None:
    """Open the page from the integration's Configure button."""
    # A new address for each version of the script gets past browser caches.
    script = await hass.async_add_executor_job(_FILE.read_bytes)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=DOMAIN,
        webcomponent_name="ha2atv-notifications-settings",
        module_url=f"{_URL}?{sha256(script).hexdigest()[:12]}",
        require_admin=True,
        config_panel_domain=DOMAIN,
    )


@callback
def remove_page(hass: HomeAssistant) -> None:
    """Take the page away."""
    frontend.async_remove_panel(hass, DOMAIN, warn_if_unknown=False)


@callback
def _screen(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> AlertScreen | None:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    connection.send_error(
        msg["id"], websocket_api.ERR_NOT_FOUND, "HA2ATV Notifications is not running"
    )
    return None


@websocket_api.websocket_command({probatio.Required("type"): f"{DOMAIN}/settings"})
@websocket_api.require_admin
@callback
def _ws_settings(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the settings in use and everything there is to choose from."""
    if (screen := _screen(hass, connection, msg)) is None:
        return
    options = screen.entry.options
    connection.send_result(
        msg["id"],
        {
            "settings": {
                **{
                    key: options.get(key, NEW.get(key, some[0]))
                    for key, some in CHOICES.items()
                },
                **{key: options.get(key, usual) for key, usual in QUIET_TIMES.items()},
                CONF_DOOR_NOTE_TEXT: options.get(CONF_DOOR_NOTE_TEXT) or DOOR_NOTE,
            },
            "door_note": {"text": DOOR_NOTE, "longest": MAX_DOOR_NOTE_LENGTH},
            "choices": CHOICES,
            "categories": screen.categories.listing(),
            "colors": {
                name: f"#{red:02x}{green:02x}{blue:02x}"
                for name, (red, green, blue) in TILE_COLORS.items()
            },
        },
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/save",
        probatio.Required("settings"): {
            **{probatio.Optional(key): probatio.In(some) for key, some in CHOICES.items()},
            probatio.Optional(CONF_DOOR_NOTE_TEXT): probatio.All(
                str, probatio.Length(max=MAX_DOOR_NOTE_LENGTH)
            ),
            **{probatio.Optional(key): probatio.Match(_TIME) for key in QUIET_TIMES},
        },
    }
)
@websocket_api.require_admin
@callback
def _ws_save(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Keep the changed settings. The next alert uses them."""
    if (screen := _screen(hass, connection, msg)) is None:
        return
    hass.config_entries.async_update_entry(
        screen.entry, options={**screen.entry.options, **msg["settings"]}
    )
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/category",
        probatio.Required("name"): str,
        probatio.Required("on"): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_category(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Turn a category on or off."""
    if (screen := _screen(hass, connection, msg)) is None:
        return
    if await screen.async_switch_category(msg["name"], msg["on"]):
        connection.send_result(msg["id"])
    else:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such category")


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/preview",
        probatio.Required("sample"): probatio.In(["one", "list", "opened"]),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_preview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the picture Apple TV would get for a sample alert."""
    if (screen := _screen(hass, connection, msg)) is None:
        return
    image = await screen.async_preview(msg["sample"])
    connection.send_result(
        msg["id"], {"image": f"data:image/jpeg;base64,{b64encode(image).decode()}"}
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/test",
        probatio.Optional("details", default=False): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_test(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send a test alert, and say whether it has to wait for the one on screen."""
    if (screen := _screen(hass, connection, msg)) is None:
        return
    waiting = screen.busy
    await screen.async_send_test(details=msg["details"])
    connection.send_result(msg["id"], {"waiting": waiting})


@websocket_api.websocket_command({probatio.Required("type"): f"{DOMAIN}/connection"})
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_connection(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return which doorbells are paired, and the address and ports they use."""
    if (screen := _screen(hass, connection, msg)) is None:
        return
    connection.send_result(msg["id"], await async_connection(hass, screen.entry))


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/ready_made",
        probatio.Required("name"): probatio.In(NAMES),
        probatio.Required("language"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_ready_made(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return a ready-made automation, for the page to add to Home Assistant."""
    name, language = msg["name"], msg["language"]
    if (saved := (await _async_saved(hass)).get(name)) is not None:
        # An update stays in the language it was set up in.
        language = (
            await hass.async_add_executor_job(language_of, name, saved.name) or language
        )
    yaml = await hass.async_add_executor_job(ready_made, name, language)
    path = f"{DOMAIN}/{name}.yaml"
    connection.send_result(msg["id"], {"path": path, "yaml": yaml})


@websocket_api.websocket_command({probatio.Required("type"): f"{DOMAIN}/outdated"})
@websocket_api.require_admin
@websocket_api.async_response
async def _ws_outdated(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the ready-made automations in Home Assistant that have a newer version."""
    saved = await _async_saved(hass)
    connection.send_result(
        msg["id"], [name for name, one in saved.items() if outdated(name, one.data)]
    )


async def _async_saved(hass: HomeAssistant) -> dict[str, Blueprint]:
    """Return the ready-made automations that were added to Home Assistant."""
    if (blueprints := hass.data.get("blueprint", {}).get("automation")) is None:
        return {}
    found = await blueprints.async_get_blueprints()
    return {
        name: one
        for name in NAMES
        if isinstance(one := found.get(f"{DOMAIN}/{name}.yaml"), Blueprint)
    }
