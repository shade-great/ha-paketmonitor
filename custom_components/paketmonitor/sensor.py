"""Sensoren des Paketmonitors."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import (
    STATUS_DELIVERED,
    STATUS_ORDERED,
    STATUS_PICKUP,
    STATUS_PROBLEM,
    STATUS_TODAY,
    STATUS_TRANSIT,
)
from .coordinator import PaketmonitorConfigEntry, PaketmonitorCoordinator
from .deliveries import delivery_text, upcoming
from .entity import PaketmonitorEntity

PARALLEL_UPDATES = 0

# Schlüssel -> (gezählte Status, Symbol)
COUNTERS = {
    "bestellt": ({STATUS_ORDERED}, "mdi:cart-check"),
    "unterwegs": ({STATUS_TRANSIT, STATUS_TODAY}, "mdi:truck-fast"),
    "heute": ({STATUS_TODAY}, "mdi:truck-delivery"),
    "handeln": ({STATUS_PICKUP, STATUS_PROBLEM}, "mdi:package-variant-closed-remove"),
    "zugestellt": ({STATUS_DELIVERED}, "mdi:package-variant-closed-check"),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PaketmonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Legt die Sensoren an."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            ParcelsSensor(coordinator),
            ArchiveSensor(coordinator),
            *(CounterSensor(coordinator, key) for key in COUNTERS),
            NextDeliverySensor(coordinator),
            LastCheckSensor(coordinator),
        ]
    )


class ParcelsSensor(PaketmonitorEntity, SensorEntity):
    """Alle Pakete als Liste, Grundlage des Dashboards."""

    _attr_icon = "mdi:package-variant-closed"
    _unrecorded_attributes = frozenset({"pakete"})  # Datenbank schonen

    def __init__(self, coordinator: PaketmonitorCoordinator) -> None:
        super().__init__(coordinator, "sensor", "pakete")

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"pakete": self.coordinator.data}


class ArchiveSensor(PaketmonitorEntity, SensorEntity):
    """Erledigte Pakete mit vollständigem Verlauf."""

    _attr_icon = "mdi:archive"
    _unrecorded_attributes = frozenset({"pakete"})

    def __init__(self, coordinator: PaketmonitorCoordinator) -> None:
        super().__init__(coordinator, "sensor", "archiv")

    @property
    def native_value(self) -> int:
        return len(self.coordinator.archive)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"pakete": self.coordinator.archive}


class CounterSensor(PaketmonitorEntity, SensorEntity):
    """Zählt Pakete mit bestimmtem Status."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: PaketmonitorCoordinator, key: str) -> None:
        super().__init__(coordinator, "sensor", key)
        self._statuses, self._attr_icon = COUNTERS[key]

    @property
    def native_value(self) -> int:
        return sum(p["status"] in self._statuses for p in self.coordinator.data)


class NextDeliverySensor(PaketmonitorEntity, SensorEntity):
    """Tag der nächsten erwarteten Lieferung."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_icon = "mdi:calendar-clock"
    _unrecorded_attributes = frozenset({"text"})

    def __init__(self, coordinator: PaketmonitorCoordinator) -> None:
        super().__init__(coordinator, "sensor", "naechste_lieferung")

    @property
    def native_value(self) -> date | None:
        deliveries = upcoming(self.coordinator.data, dt_util.now().date())
        return deliveries[0][0] if deliveries else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        today = dt_util.now().date()
        deliveries = upcoming(self.coordinator.data, today)
        if not deliveries:
            return {"text": "Keine Lieferung angekündigt", "count": 0}
        day, parcel = deliveries[0]
        return {
            "text": delivery_text(day, parcel, today),
            "count": sum(other == day for other, _ in deliveries),
            **{
                key: parcel[key]
                for key in ("title", "carrier_name", "status", "eta_end", "window", "place")
            },
        }


class LastCheckSensor(PaketmonitorEntity, SensorEntity):
    """Zeitpunkt des letzten erfolgreichen Abrufs."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: PaketmonitorCoordinator) -> None:
        super().__init__(coordinator, "sensor", "letzter_abruf")

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.last_check
