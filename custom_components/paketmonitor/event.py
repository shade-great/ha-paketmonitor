"""Ereignis bei jedem Statuswechsel eines Pakets."""

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import NOTIFY_EVENTS
from .coordinator import PaketmonitorConfigEntry
from .entity import PaketmonitorEntity

PARALLEL_UPDATES = 0
FIELDS = ("id", "title", "carrier_name", "eta", "eta_end", "window", "place")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PaketmonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Legt das Ereignis an."""
    async_add_entities([StatusEvent(entry.runtime_data, "event", "paketstatus")])


class StatusEvent(PaketmonitorEntity, EventEntity):
    """Löst unabhängig von den Handy-Meldungen aus."""

    _attr_icon = "mdi:package-variant-closed"
    _attr_event_types = NOTIFY_EVENTS

    @property
    def available(self) -> bool:
        return True  # sonst sähe eine Störung wie ein neues Ereignis aus

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self.coordinator.status_signal, self._async_status_changed
            )
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Ein Abruf ohne Statuswechsel ist kein Ereignis."""

    @callback
    def _async_status_changed(self, parcel: dict[str, Any]) -> None:
        self._trigger_event(parcel["status"], {key: parcel[key] for key in FIELDS})
        self.async_write_ha_state()
