"""Paketliste: führt ausgewertete Mails zu Paketen mit Verlauf und Archiv zusammen."""

from __future__ import annotations

from datetime import datetime, timedelta
import re
from typing import Any

from .const import (
    CARRIERS,
    MAX_ARCHIVE,
    ORDER_STALE_DAYS,
    STALE_DAYS,
    STATUS_CANCELLED,
    STATUS_DELIVERED,
    STATUS_INFO,
    STATUS_ORDERED,
    STATUS_TODAY,
    STATUS_TRANSIT,
)
from .parser import ShippingMail

TRACKING_URL = {
    "dhl": "https://www.dhl.de/de/privatkunden/dhl-sendungsverfolgung.html?piececode={}",
    "hermes": "https://www.myhermes.de/empfangen/sendungsverfolgung/sendungsinformation#{}",
    "dpd": "https://my.dpd.de/redirect.aspx?action=1&parcelno={}",
    "gls": "https://gls-group.com/DE/de/paketverfolgung/?match={}",
    "ups": "https://www.ups.com/track?loc=de_DE&tracknum={}",
    "fedex": "https://www.fedex.com/fedextrack/?trknbr={}",
}
CLOSED = (STATUS_DELIVERED, STATUS_CANCELLED)
MAX_HISTORY = 30

type Parcel = dict[str, Any]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value)


class ParcelList:
    """Verwaltet laufende und erledigte Pakete als einfache Dictionaries."""

    def __init__(
        self,
        parcels: dict[str, Parcel] | None = None,
        archive: dict[str, Parcel] | None = None,
    ) -> None:
        self.parcels = parcels or {}
        self.archive = archive or {}
        for parcel in (*self.parcels.values(), *self.archive.values()):
            # Daten aus Version 1.0 kennen noch keinen Verlauf
            parcel.setdefault("eta_end", None)
            parcel.setdefault("place", None)
            parcel.setdefault("delivered_time", None)
            parcel.setdefault(
                "history",
                [{"time": parcel["updated"], "status": parcel["status"], "text": ""}],
            )

    def _find_order(self, mail: ShippingMail) -> list[str]:
        """Sucht zu einer Bestell- oder Shopmail das passende Paket, auch im Archiv."""
        everything = {**self.archive, **self.parcels}
        orders = set(mail.orders)
        slug = _slug(mail.title)
        same_order = [k for k, p in everything.items() if orders & set(p["orders"])]
        if mail.carrier == "shop":
            if orders:
                return same_order[-1:]
            return [
                k
                for k, p in self.parcels.items()
                if p["carrier"] == "shop" and _slug(p["title"]) == slug
            ][-1:]
        exact = [k for k in same_order if _slug(everything[k]["title"]) == slug]
        if exact or mail.orders:
            return exact[-1:]
        # Ohne Bestellnummer: nur Pakete, die kurz nach der Bestellung verschickt wurden
        return [
            k
            for k, p in everything.items()
            if p["carrier"] == mail.carrier
            and _slug(p["title"]) == slug
            and timedelta(0) <= _time(p["history"][0]["time"]) - mail.when < timedelta(days=30)
        ][:1]

    def _adopt_order(self, key: str) -> None:
        """Verbindet ein neues Paket mit der offenen Bestellung desselben Shops."""
        parcel = self.parcels[key]
        words = _slug(parcel["title"]).split("-")
        if len(words[0]) < 4:
            return
        matches = [
            k
            for k, p in self.parcels.items()
            if p["carrier"] == "shop"
            and p["status"] in (STATUS_ORDERED, STATUS_TRANSIT)
            and _slug(p["title"]).split("-")[0] == words[0]
        ]
        if len(matches) != 1:  # mehrere offene Bestellungen: lieber nicht raten
            return
        order = self.parcels.pop(matches[0])
        for field in ("orders", "history", "eta", "eta_end", "place"):
            parcel[field] = order[field]

    def _find(self, mail: ShippingMail) -> list[str]:
        """Sucht bereits bekannte Pakete zu dieser Mail."""
        if mail.status == STATUS_ORDERED or mail.carrier == "shop":
            return self._find_order(mail)
        if mail.tracking:
            return [
                key
                for key, p in {**self.archive, **self.parcels}.items()
                if p["carrier"] == mail.carrier and p["tracking"] == mail.tracking
            ]
        is_open = {
            k: p
            for k, p in self.parcels.items()
            if p["carrier"] == mail.carrier and p["status"] not in CLOSED
        }
        slug = _slug(mail.title)
        by_title = [k for k, p in is_open.items() if slug and _slug(p["title"]) == slug]
        if mail.carrier == "amazon":
            by_order = [k for k, p in is_open.items() if set(p["orders"]) & set(mail.orders)]
            if mail.several:
                return sorted(set(by_title) | set(by_order))
            both = [k for k in by_title if k in by_order]
            return (both or by_title)[:1]
        # Ohne Sendungsnummer: das jüngste offene Paket desselben Versenders
        return sorted(by_title, key=lambda k: _time(is_open[k]["updated"]), reverse=True)[:1]

    def _create(self, mail: ShippingMail) -> str:
        ident = mail.tracking or f"{_slug(mail.title) or 'paket'}-{mail.when:%Y%m%d%H%M%S}"
        key = f"{mail.carrier}-{ident}".lower()
        self.parcels[key] = {
            "id": key,
            "carrier": mail.carrier,
            "carrier_name": CARRIERS[mail.carrier],
            "title": mail.title or "Paket",
            "tracking": mail.tracking,
            "orders": mail.orders,
            "status": None,
            "eta": None,
            "eta_end": None,
            "window": None,
            "place": None,
            "delivered_time": None,
            "url": (
                TRACKING_URL[mail.carrier].format(mail.tracking)
                if mail.tracking and mail.carrier in TRACKING_URL
                else None
            ),
            "updated": mail.when.isoformat(),
            "history": [],
        }
        return key

    @staticmethod
    def _remember(parcel: Parcel, mail: ShippingMail) -> None:
        """Ergänzt den Verlauf, zeitlich sortiert und ohne Wiederholungen."""
        history = parcel["history"]
        if any(
            e["status"] == mail.status
            and e["text"] in ("", mail.text)
            and _time(e["time"]).date() == mail.when.date()
            for e in history
        ):
            return
        history.append(
            {"time": mail.when.isoformat(), "status": mail.status, "text": mail.text}
        )
        history.sort(key=lambda e: _time(e["time"]))
        del history[: max(0, len(history) - MAX_HISTORY)]

    def repair(self, mail: ShippingMail, repaired: dict[str, datetime]) -> None:
        """Ergänzt offene Pakete aus einer Mail, die früher schlechter gelesen wurde.

        Legt nichts an und ändert keinen Status. Gelöschte Pakete bleiben gelöscht.
        """
        for key, parcel in self.parcels.items():
            if parcel["carrier"] != mail.carrier or parcel["status"] in CLOSED:
                continue
            if mail.orders and parcel["orders"] and not set(mail.orders) & set(parcel["orders"]):
                continue
            entry = next(
                (
                    e
                    for e in parcel["history"]
                    if e["status"] == mail.status and e["text"] == mail.text
                ),
                None,
            )
            if entry is None:
                continue
            parcel["place"] = parcel["place"] or mail.place or mail.city
            if _time(entry["time"]) - mail.when > timedelta(hours=12):
                # Versanddatum statt Datum der Weiterleitung
                if parcel["updated"] == entry["time"]:
                    parcel["updated"] = mail.when.isoformat()
                entry["time"] = mail.when.isoformat()
                parcel["history"].sort(key=lambda e: _time(e["time"]))
            if (
                mail.eta
                and parcel["status"] in (STATUS_ORDERED, STATUS_TRANSIT)
                # Bei mehreren Mails zählt die Angabe der jüngsten
                and (parcel["eta"] is None if key not in repaired else mail.when > repaired[key])
            ):
                parcel["eta"], parcel["eta_end"] = mail.eta, mail.eta_end
                repaired[key] = mail.when

    def apply(self, mail: ShippingMail) -> list[Parcel]:
        """Übernimmt eine Mail und liefert Pakete mit geändertem Status."""
        keys = self._find(mail)
        if mail.status == STATUS_INFO:
            for key in keys:
                parcel = self.parcels.get(key)
                if parcel and mail.place and parcel["status"] not in CLOSED:
                    parcel["place"] = mail.place
            return []
        if not keys:
            if mail.status == STATUS_CANCELLED:
                return []
            keys = [self._create(mail)]
            if mail.carrier not in ("amazon", "shop") and mail.title:
                self._adopt_order(keys[0])

        changed = []
        for key in keys:
            if key in self.archive:
                parcel = self.archive[key]
                self._remember(parcel, mail)
                if mail.status == STATUS_ORDERED:
                    continue
                late = mail.when < _time(parcel["updated"])
                if parcel["status"] in CLOSED or late:
                    continue
                # Ohne Zustellmeldung archiviert, jetzt bewegt es sich wieder
                self.parcels[key] = self.archive.pop(key)
            parcel = self.parcels[key]
            self._remember(parcel, mail)
            if parcel["title"] == "Paket" and mail.title:
                parcel["title"] = mail.title
            if mail.carrier == "shop" and parcel["carrier"] != "shop":
                continue  # der Paketdienst weiß es genauer
            if mail.status == STATUS_ORDERED and parcel["status"] not in (None, STATUS_ORDERED):
                # Nachgereichte Bestellmail: nur ergänzen, was noch fehlt
                parcel["orders"] = parcel["orders"] or mail.orders
                parcel["place"] = parcel["place"] or mail.city
                if parcel["status"] == STATUS_TRANSIT and not parcel["eta"]:
                    parcel["eta"], parcel["eta_end"] = mail.eta, mail.eta_end
                continue
            if parcel["status"] is not None and (
                parcel["status"] in CLOSED or mail.when < _time(parcel["updated"])
            ):
                continue  # verspätete Mail ergänzt nur den Verlauf
            if mail.eta:
                parcel["eta"], parcel["eta_end"] = mail.eta, mail.eta_end
            parcel["window"] = mail.window
            parcel["place"] = mail.place or parcel["place"] or mail.city
            parcel["delivered_time"] = mail.delivered_time
            parcel["updated"] = mail.when.isoformat()
            if parcel["status"] != mail.status:
                parcel.pop("announce", None)
                parcel["status"] = mail.status
                if mail.status == STATUS_CANCELLED:
                    self.archive[key] = self.parcels.pop(key)
                else:
                    changed.append(dict(parcel))
        return changed

    def cleanup(self, now: datetime, archive_after: int, archive_days: int) -> None:
        """Passt Status an den Tag an und pflegt das Archiv."""
        today = now.date().isoformat()
        for key, parcel in list(self.parcels.items()):
            updated = _time(parcel["updated"])
            limit = {
                STATUS_DELIVERED: archive_after,
                STATUS_ORDERED: ORDER_STALE_DAYS,
            }.get(parcel["status"], STALE_DAYS)
            if now - updated > timedelta(days=limit):
                self.archive[key] = self.parcels.pop(key)
            elif parcel["status"] == STATUS_TODAY:
                due = parcel["eta"] or updated.astimezone(now.tzinfo).date().isoformat()
                if due < today:
                    # Angekündigt, aber keine Zustellung gemeldet. Der alte Termin
                    # bleibt stehen und erscheint als „war erwartet“.
                    parcel.update(status=STATUS_TRANSIT, eta=due, eta_end=None, window=None)
                    parcel.pop("announce", None)
            elif (
                parcel["status"] == STATUS_TRANSIT
                and parcel["eta"] == today
                and parcel["eta_end"] in (None, today)
            ):
                # Der angekündigte Liefertag ist da, auch ohne weitere Mail
                parcel["status"] = STATUS_TODAY
                if parcel.get("announced") != today:  # höchstens eine Meldung am Tag
                    parcel["announce"] = True
        keep = sorted(
            (
                (key, p)
                for key, p in self.archive.items()
                if now - _time(p["updated"]) <= timedelta(days=archive_days)
            ),
            key=lambda item: _time(item[1]["updated"]),
            reverse=True,
        )
        self.archive = dict(keep[:MAX_ARCHIVE])
