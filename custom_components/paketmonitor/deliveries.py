"""Erwartete Lieferungen, abgeleitet aus der Paketliste."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta, tzinfo
import re
from typing import Any

from .const import STATUS_ORDERED, STATUS_TODAY, STATUS_TRANSIT

EXPECTED = (STATUS_TODAY, STATUS_TRANSIT, STATUS_ORDERED)
WEEKDAYS = ("Mo.", "Di.", "Mi.", "Do.", "Fr.", "Sa.", "So.")
TIME_RANGE = re.compile(r"(\d{1,2}):(\d{2})\D+(\d{1,2}):(\d{2})")

type Parcel = dict[str, Any]


def period(parcel: Parcel) -> tuple[date, date] | None:
    """Erster und letzter möglicher Liefertag."""
    if parcel["status"] not in EXPECTED or not parcel["eta"]:
        return None
    start = date.fromisoformat(parcel["eta"][:10])
    end = date.fromisoformat((parcel["eta_end"] or parcel["eta"])[:10])
    return start, max(start, end)


def times(parcel: Parcel, day: date, zone: tzinfo) -> tuple[datetime, datetime] | None:
    """Zeitfenster als Uhrzeiten, falls die Mail eines nennt."""
    if not (match := TIME_RANGE.search(parcel["window"] or "")):
        return None
    hour, minute, end_hour, end_minute = map(int, match.groups())
    try:
        start = datetime.combine(day, time(hour, minute), zone)
        end = datetime.combine(day, time(end_hour, end_minute), zone)
    except ValueError:
        return None
    return (start, end) if start < end else None


def upcoming(parcels: Iterable[Parcel], today: date) -> list[tuple[date, Parcel]]:
    """Noch erwartete Lieferungen, die nächste zuerst. Verstrichene Termine fehlen."""
    result = []
    for parcel in parcels:
        if (days := period(parcel)) and days[1] >= today:
            result.append((max(days[0], today), parcel))
    # Am selben Tag zuerst, was sicher und früh kommt
    return sorted(
        result,
        key=lambda item: (
            item[0],
            EXPECTED.index(item[1]["status"]),
            (item[1]["window"] or "99").partition(":")[0].zfill(2),
            item[1]["title"],
        ),
    )


def day_text(day: date, today: date) -> str:
    """Heute, Morgen oder Wochentag mit Datum."""
    ahead = (day - today).days
    if ahead in (0, 1):
        return ("Heute", "Morgen")[ahead]
    return f"{WEEKDAYS[day.weekday()]} {day:%d.%m.}"


def delivery_text(day: date, parcel: Parcel, today: date) -> str:
    """Ein Satz für Anzeigen und Ansagen, z. B. „Morgen: Lampenwelt, 10:00–12:30 Uhr“."""
    label = day_text(day, today)
    days = period(parcel)
    if days and days[1] > day:
        label += f" bis {day_text(days[1], today)}"
    text = f"{label}: {parcel['title']}"
    return f"{text}, {parcel['window']} Uhr" if parcel["window"] else text


def calendar_span(
    parcel: Parcel, zone: tzinfo
) -> tuple[date, date] | tuple[datetime, datetime] | None:
    """Beginn und Ende für den Kalender, das Ende zählt nicht mehr mit."""
    if not (days := period(parcel)):
        return None
    if days[0] == days[1] and (span := times(parcel, days[0], zone)):
        return span
    return days[0], days[1] + timedelta(days=1)
