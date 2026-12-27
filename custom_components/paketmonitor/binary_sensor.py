"""Verbindung zum Postfach."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import PaketmonitorConfigEntry
from .entity import PaketmonitorEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PaketmonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Legt den Verbindungssensor an."""
    async_add_entities([MailboxSensor(entry.runtime_data, "binary_sensor", "postfach")])


class MailboxSensor(PaketmonitorEntity, BinarySensorEntity):
    """Aus, sobald ein Abruf scheitert, etwa wegen eines ungültigen Passworts."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        return True  # gerade der Fehler soll sichtbar sein

    @property
    def is_on(self) -> bool:
        return self.coordinator.last_update_success
