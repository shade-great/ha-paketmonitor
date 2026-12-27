"""Taste zum sofortigen Abruf."""

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import PaketmonitorConfigEntry
from .entity import PaketmonitorEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PaketmonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Legt die Taste an."""
    async_add_entities([RefreshButton(entry.runtime_data, "button", "abrufen")])


class RefreshButton(PaketmonitorEntity, ButtonEntity):
    """Ruft das Postfach sofort ab."""

    _attr_icon = "mdi:email-sync"

    @property
    def available(self) -> bool:
        return True  # gerade nach einem Fehler soll man es erneut versuchen können

    async def async_press(self) -> None:
        await self.coordinator.async_request_refresh()
