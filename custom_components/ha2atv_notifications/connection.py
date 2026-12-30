"""Whether each doorbell is in Apple Home yet, and what its connection needs."""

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
    """Return Home Assistant's address, and each doorbell HomeKit Bridge offers."""
    offered = [(None, entry.data.get(CONF_HOMEKIT_ENTRY_ID))]
    for tv, homekit_id in entry.data.get(CONF_TV_HOMEKIT_ENTRY_IDS, {}).items():
        if tv in entry.subentries:
            offered.append((entry.subentries[tv].title, homekit_id))
    doorbells = []
    for name, homekit_id in offered:
        homekit = homekit_id and hass.config_entries.async_get_entry(homekit_id)
        if not homekit or homekit.state is not ConfigEntryState.LOADED:
            continue
        try:
            paired = bool(homekit.runtime_data.homekit.driver.state.paired)
        except AttributeError:
            # HomeKit Bridge is still starting, or keeps this elsewhere now.
            continue
        doorbells.append(
            {
                "name": name,
                "port": homekit.data[CONF_PORT],
                "paired": paired,
                "late": not paired
                and dt_util.utcnow() - homekit.created_at > LONG_ENOUGH,
            }
        )
    addresses = await network.async_get_announce_addresses(hass)
    address = next((one for one in addresses if ":" not in one), None)
    return {
        "address": address,
        # A home network can use these addresses too, so the page checks its own as well.
        "maybe_docker": address is not None
        and is_docker_env()
        and ip_address(address) in DOCKER_NETWORKS,
        "doorbells": doorbells if address else [],
    }
