"""Whether each doorbell is in Apple Home yet, and what its connection needs."""

from contextlib import suppress
from datetime import timedelta
from ipaddress import ip_address, ip_network
from typing import Any

from homeassistant.components import network
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util.package import is_docker_env

from .const import CONF_HOMEKIT_ENTRY_ID, CONF_TV_HOMEKIT_ENTRY_IDS
from .screen import AlertsConfigEntry

# Pairing takes a minute or two. After this long, something is probably in the way.
LONG_ENOUGH = timedelta(minutes=10)
# Where Docker puts containers that are not on the host's own network.
DOCKER_NETWORKS = ip_network("172.16.0.0/12")


async def async_connection(
    hass: HomeAssistant, entry: AlertsConfigEntry
) -> dict[str, Any]:
    """Return Home Assistant's addresses, and each doorbell HomeKit Bridge offers."""
    offered = [(None, entry.data.get(CONF_HOMEKIT_ENTRY_ID))]
    for tv, homekit_id in entry.data.get(CONF_TV_HOMEKIT_ENTRY_IDS, {}).items():
        if tv in entry.subentries:
            offered.append((entry.subentries[tv].title, homekit_id))
    doorbells = []
    for name, homekit_id in offered:
        homekit = homekit_id and hass.config_entries.async_get_entry(homekit_id)
        if not homekit or homekit.disabled_by:
            continue
        paired = None
        if homekit.state is ConfigEntryState.LOADED:
            # Unknown while HomeKit Bridge starts, or if it keeps this elsewhere one day.
            with suppress(AttributeError):
                paired = bool(homekit.runtime_data.homekit.driver.state.paired)
        doorbells.append(
            {
                "name": name,
                "port": homekit.data[CONF_PORT],
                "paired": paired,
                "late": paired is False
                and dt_util.utcnow() - homekit.created_at > LONG_ENOUGH,
            }
        )
    announced = await network.async_get_announce_addresses(hass)
    addresses = [address for address in announced if ":" not in address]
    return {
        "addresses": addresses,
        # A home network can use these addresses too, so the page checks its own as well.
        "maybe_docker": is_docker_env()
        and bool(addresses)
        and all(ip_address(address) in DOCKER_NETWORKS for address in addresses),
        "doorbells": doorbells if addresses else [],
    }
