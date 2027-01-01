"""Reads what a sensor did, for the graph in a notification."""

from datetime import datetime
from math import isfinite

from homeassistant.components.recorder import get_instance, history
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .alert_queue import Alert
from .graph import Graph


def _name(hass: HomeAssistant, entity_id: str) -> str:
    """Return the name of a sensor without that of its device, which is often long."""
    entry = er.async_get(hass).async_get(entity_id)
    if entry and entry.has_entity_name and (name := entry.name or entry.original_name):
        return name
    state = hass.states.get(entity_id)
    return state.name if state else entity_id


def _value(state: str) -> float | None:
    try:
        value = float(state)
    except ValueError:
        return None
    # A faulty sensor can send numbers too large to draw.
    return value if isfinite(value) and abs(value) < 1e15 else None


async def async_graph(
    hass: HomeAssistant, alert: Alert, clock: str, peak: str, comma: bool
) -> Graph | None:
    """Return the graph of an alert, or None if Home Assistant has no history of it.

    `clock` is how to write a time, "12_hour" or "24_hour".
    """
    if not alert.graph or "recorder" not in hass.config.components:
        return None
    start = dt_util.utc_from_timestamp(alert.graph_from)
    end = dt_util.utc_from_timestamp(alert.graph_to)
    found = await get_instance(hass).async_add_executor_job(
        history.state_changes_during_period, hass, start, end, alert.graph, True
    )
    points = [
        (max(state.last_updated_timestamp, alert.graph_from), value)
        for state in found.get(alert.graph, [])
        if (value := _value(state.state)) is not None
    ]
    # The last few seconds may not be in the history yet.
    now = hass.states.get(alert.graph)
    unit = str(now.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or "") if now else ""
    if (
        now
        and now.last_updated_timestamp <= alert.graph_to
        and (value := _value(now.state)) is not None
    ):
        points.append((max(now.last_updated_timestamp, alert.graph_from), value))
    if not points:
        return None
    return Graph(
        _name(hass, alert.graph),
        unit,
        tuple(points),
        alert.graph_from,
        alert.graph_to,
        clock_time(dt_util.as_local(start), clock),
        clock_time(dt_util.as_local(end), clock),
        peak,
        comma,
    )


def clock_time(when: datetime, clock: str) -> str:
    """Return a time as the notifications write it."""
    if clock == "12_hour":
        return f"{when.hour % 12 or 12}:{when:%M}"
    return f"{when:%H:%M}"
