"""The doorbell that makes Apple TV show the camera."""

from homeassistant.components.event import (
    DoorbellEventType,
    EventDeviceClass,
    EventEntity,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .alert_queue import Alert
from .const import EVENT_SHOWN, MAX_ACTIVITY_LENGTH
from .entity import AlertsEntity, add_for_each_doorbell
from .plain_text import one_line
from .screen import AlertsConfigEntry, Doorbell


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AlertsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the doorbell."""
    add_for_each_doorbell(entry, async_add_entities, AlertDoorbell)


class AlertDoorbell(AlertsEntity, EventEntity):
    """Rings once for each alert picture."""

    _attr_device_class = EventDeviceClass.DOORBELL
    _attr_event_types = [DoorbellEventType.RING]
    _attr_translation_key = "doorbell"

    def __init__(self, entry: AlertsConfigEntry, doorbell: Doorbell) -> None:
        """Set up the doorbell."""
        super().__init__(entry, doorbell, "doorbell")

    async def async_added_to_hass(self) -> None:
        """Listen for rings."""
        await super().async_added_to_hass()
        self.doorbell.on_ring = self._async_ring

    async def async_will_remove_from_hass(self) -> None:
        """Stop listening for rings."""
        self.doorbell.on_ring = None

    @callback
    def _async_ring(self, alerts: list[Alert]) -> None:
        self._trigger_event(DoorbellEventType.RING)
        self.async_write_ha_state()
        for alert in (one for some in alerts for one in some.others or (some,)):
            text = one_line(alert.title, alert.message, MAX_ACTIVITY_LENGTH)
            self.hass.bus.async_fire(
                EVENT_SHOWN,
                {
                    # Lists it on the page of the device and of the entity too.
                    "device_id": self.device_entry.id if self.device_entry else None,
                    "entity_id": self.entity_id,
                    "name": self.doorbell.name,
                    "text": text,
                },
            )
