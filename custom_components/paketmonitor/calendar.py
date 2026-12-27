"""Kalender mit den erwarteten Lieferungen."""

from datetime import datetime
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import STATUS_TEXT
from .coordinator import PaketmonitorConfigEntry
from .deliveries import calendar_span
from .entity import PaketmonitorEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PaketmonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Legt den Kalender an."""
    async_add_entities([DeliveryCalendar(entry.runtime_data, "calendar", "lieferungen")])


def _event(parcel: dict[str, Any], span: tuple[Any, Any]) -> CalendarEvent:
    lines = [f"Status: {STATUS_TEXT[parcel['status']]}"]
    if parcel["window"]:
        lines.append(f"Zeitfenster: {parcel['window']} Uhr")
    return CalendarEvent(
        start=span[0],
        end=span[1],
        summary=f"{parcel['carrier_name']}: {parcel['title']}",
        description="\n".join(lines),
        location=parcel["place"],
        uid=parcel["id"],
    )


class DeliveryCalendar(PaketmonitorEntity, CalendarEntity):
    """Zeigt offene Pakete mit bekanntem Liefertermin."""

    _attr_icon = "mdi:calendar-clock"

    def _events(self) -> list[CalendarEvent]:
        zone = dt_util.get_default_time_zone()
        events = [
            _event(parcel, span)
            for parcel in self.coordinator.data
            if (span := calendar_span(parcel, zone))
        ]
        return sorted(events, key=lambda event: event.start_datetime_local)

    @property
    def event(self) -> CalendarEvent | None:
        """Laufende oder nächste Lieferung."""
        now = dt_util.now()
        return next((e for e in self._events() if e.end_datetime_local > now), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Lieferungen im angezeigten Zeitraum."""
        return [
            e
            for e in self._events()
            if e.start_datetime_local < end_date and e.end_datetime_local > start_date
        ]
