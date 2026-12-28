"""Regelmäßiger Abruf, Speicherung und Meldungen."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    ANNOUNCE_HOUR,
    CARRIERS,
    CONF_ARCHIVE_AFTER,
    CONF_ARCHIVE_DAYS,
    CONF_CARRIERS,
    CONF_EVENTS,
    CONF_FOLDER,
    CONF_INTERVAL,
    CONF_LOOKBACK,
    CONF_NOTIFY,
    CONF_SERVER,
    DEFAULT_ARCHIVE_AFTER,
    DEFAULT_ARCHIVE_DAYS,
    DEFAULT_EVENTS,
    DEFAULT_INTERVAL,
    DEFAULT_LOOKBACK,
    DOMAIN,
    PARSER_VERSION,
    STATUS_DELIVERED,
    STATUS_ORDERED,
    STATUS_PICKUP,
    STATUS_TEXT,
    STATUS_TODAY,
    STATUS_TRANSIT,
)
from .mailbox import CannotConnect, FetchResult, FolderNotFound, InvalidAuth, fetch_new
from .parser import parse_mail
from .store import ParcelList

_LOGGER = logging.getLogger(__name__)

type PaketmonitorConfigEntry = ConfigEntry[PaketmonitorCoordinator]


def storage(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Speicher für die Paketliste eines Postfachs."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


class PaketmonitorCoordinator(DataUpdateCoordinator[list[dict[str, Any]]]):
    """Holt Mails, pflegt die Paketliste und verschickt Meldungen."""

    config_entry: PaketmonitorConfigEntry

    def __init__(self, hass: HomeAssistant, entry: PaketmonitorConfigEntry) -> None:
        self.options = entry.options
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                minutes=int(self.options.get(CONF_INTERVAL, DEFAULT_INTERVAL))
            ),
        )
        self._store = storage(hass, entry.entry_id)
        self._list = ParcelList()
        self._uidvalidity: str | None = None
        self._last_uid = 0
        self._reread_until = 0  # nach einem Update: bis zu dieser UID nachlesen
        self._add_orders = False  # Bestellungen kannte Version 1.1 noch nicht
        self._repaired: dict[str, datetime] = {}
        self._quiet = True  # erstes Einlesen ohne Meldungen
        self._lock = asyncio.Lock()
        self.last_check: datetime | None = None
        self.status_signal = f"{DOMAIN}_{entry.entry_id}_status"

    async def async_load(self) -> None:
        """Lädt die gespeicherte Paketliste, damit sie nach dem Start sofort da ist."""
        if saved := await self._store.async_load():
            self._list = ParcelList(saved["parcels"], saved.get("archive"))
            self._uidvalidity = saved["uidvalidity"]
            self._last_uid = saved["last_uid"]
            self._quiet = saved.get("quiet", False)
            self._reread_until = saved.get("reread_until", 0)
            self._add_orders = saved.get("add_orders", False)
            if last_check := saved.get("last_check"):
                self.last_check = datetime.fromisoformat(last_check)
            if saved.get("parser", 1) < PARSER_VERSION:
                self._reread_until = self._last_uid
                self._add_orders = saved.get("parser", 1) < 2 or saved.get("reread", False)
                self._last_uid = 0
        self.data = self._snapshot()

    async def _async_update_data(self) -> list[dict[str, Any]]:
        async with self._lock:  # Taste und Zeitplan nie gleichzeitig
            started = time.monotonic()
            checked = loaded = 0
            while True:
                result = await self._async_fetch()
                checked += result.checked
                loaded += len(result.mails)
                if not result.more:
                    break
                self.async_set_updated_data(self._snapshot())  # Zwischenstand zeigen
            if (duration := time.monotonic() - started) > 60:
                _LOGGER.warning(
                    "Der Abruf dauerte %.0f s (%s Mails geprüft, %s geladen)",
                    duration,
                    checked,
                    loaded,
                )
            return self._snapshot()

    async def _async_fetch(self) -> FetchResult:
        """Ein Durchgang: Mails holen, auswerten, speichern, melden."""
        data = self.config_entry.data
        now = dt_util.now()
        since = now.date() - timedelta(
            days=int(self.options.get(CONF_LOOKBACK, DEFAULT_LOOKBACK))
        )
        try:
            result: FetchResult = await self.hass.async_add_executor_job(
                fetch_new,
                data[CONF_SERVER],
                data[CONF_PORT],
                data[CONF_EMAIL],
                data[CONF_PASSWORD],
                data[CONF_FOLDER],
                since,
                self._uidvalidity,
                self._last_uid,
            )
        except InvalidAuth as err:
            raise ConfigEntryAuthFailed("Anmeldung am Postfach abgelehnt") from err
        except FolderNotFound as err:
            raise UpdateFailed(f"Ordner {data[CONF_FOLDER]} nicht gefunden") from err
        except CannotConnect as err:
            raise UpdateFailed(f"Postfach nicht erreichbar: {err}") from err

        carriers = self.options.get(CONF_CARRIERS, list(CARRIERS))
        changed: dict[str, dict[str, Any]] = {}
        before = {key: p["status"] for key, p in self._list.parcels.items()}
        same_mailbox = result.uidvalidity == self._uidvalidity
        for when, raw, uid in result.mails:
            try:
                mail = await self.hass.async_add_executor_job(
                    parse_mail, raw, dt_util.as_local(when)
                )
            except Exception:  # noqa: BLE001 - eine defekte Mail darf nichts blockieren
                _LOGGER.warning("Eine Mail konnte nicht ausgewertet werden", exc_info=True)
                continue
            if mail is None or mail.carrier not in carriers:
                continue
            if same_mailbox and uid <= self._reread_until:
                # Schon verarbeitet: nur ergänzen, was inzwischen besser erkannt wird
                if self._add_orders and (
                    mail.status == STATUS_ORDERED or mail.carrier == "shop"
                ):
                    self._list.apply(mail)
                else:
                    self._list.repair(mail, self._repaired)
            else:
                for parcel in self._list.apply(mail):
                    changed[parcel["id"]] = parcel  # nur der letzte Stand zählt

        self._list.cleanup(
            now,
            int(self.options.get(CONF_ARCHIVE_AFTER, DEFAULT_ARCHIVE_AFTER)),
            int(self.options.get(CONF_ARCHIVE_DAYS, DEFAULT_ARCHIVE_DAYS)),
        )
        # Wer nach der Tagesanpassung wieder den alten Status hat, wird nicht gemeldet
        changed = {
            key: self._list.parcels[key]
            for key in changed
            if key in self._list.parcels
            and before.get(key) != self._list.parcels[key]["status"]
        }
        for key, parcel in self._list.parcels.items():
            if not parcel.get("announce"):
                continue
            if self._quiet or now.hour >= ANNOUNCE_HOUR:
                del parcel["announce"]
                changed[key] = parcel
            else:
                changed.pop(key, None)
        for parcel in changed.values():
            if parcel["status"] == STATUS_TODAY:
                parcel["announced"] = now.date().isoformat()
        self._uidvalidity = result.uidvalidity
        self._last_uid = result.last_uid
        quiet = self._quiet
        if not result.more:
            self.last_check = now
            self._quiet = self._add_orders = False
            self._reread_until = 0
            self._repaired.clear()
        await self._async_save()
        if not quiet:  # beim ersten Einlesen keine Flut an alten Meldungen
            for parcel in changed.values():
                async_dispatcher_send(self.hass, self.status_signal, parcel)
                await self._async_notify(parcel)
        return result

    async def _async_save(self) -> None:
        await self._store.async_save(
            {
                "parcels": self._list.parcels,
                "archive": self._list.archive,
                "uidvalidity": self._uidvalidity,
                "last_uid": self._last_uid,
                "parser": PARSER_VERSION,
                "quiet": self._quiet,
                "reread_until": self._reread_until,
                "add_orders": self._add_orders,
                "last_check": self.last_check.isoformat() if self.last_check else None,
            }
        )

    @property
    def archive(self) -> list[dict[str, Any]]:
        """Erledigte Pakete, neueste zuerst."""
        return sorted(
            (dict(p) for p in self._list.archive.values()),
            key=lambda p: p["updated"],
            reverse=True,
        )

    def _snapshot(self) -> list[dict[str, Any]]:
        order = ["problem", "abholbereit", "heute", "unterwegs", "bestellt", "zugestellt"]
        newest = sorted(
            self._list.parcels.values(), key=lambda p: p["updated"], reverse=True
        )
        return [dict(p) for p in sorted(newest, key=lambda p: order.index(p["status"]))]

    async def async_remove_parcel(self, parcel_id: str) -> bool:
        """Entfernt ein Paket von Hand."""
        if (
            self._list.parcels.pop(parcel_id, None) is None
            and self._list.archive.pop(parcel_id, None) is None
        ):
            return False
        await self._async_save()
        self.async_set_updated_data(self._snapshot())
        return True

    async def _async_notify(self, parcel: dict[str, Any]) -> None:
        if parcel["status"] not in self.options.get(CONF_EVENTS, DEFAULT_EVENTS):
            return
        title = f"{parcel['carrier_name']}: {parcel['title']} {STATUS_TEXT[parcel['status']]}"
        lines = []
        if parcel["status"] == STATUS_TODAY and parcel["window"]:
            lines.append(f"Zeitfenster {parcel['window']} Uhr")
        if parcel["status"] in (STATUS_ORDERED, STATUS_TRANSIT) and parcel["eta"]:
            eta = datetime.fromisoformat(parcel["eta"])
            line = f"Voraussichtlich am {eta:%d.%m.%Y}"
            if parcel["eta_end"]:
                end = datetime.fromisoformat(parcel["eta_end"])
                line = f"Voraussichtlich {eta:%d.%m.} bis {end:%d.%m.%Y}"
            lines.append(line)
        if parcel["status"] in (STATUS_DELIVERED, STATUS_PICKUP) and parcel["place"]:
            lines.append(f"Lieferort: {parcel['place']}")
        if parcel["tracking"]:
            lines.append(f"Sendungsnummer {parcel['tracking']}")
        payload: dict[str, Any] = {
            "title": title,
            "message": "\n".join(lines) or "Keine weiteren Angaben in der Mail.",
            # Gleicher Tag: neue Meldung ersetzt die alte zum selben Paket
            "data": {"tag": f"paket-{parcel['id']}", "group": "pakete"},
        }
        if parcel["url"]:
            payload["data"].update(url=parcel["url"], clickAction=parcel["url"])
        for target in self.options.get(CONF_NOTIFY, []):
            service = target.removeprefix("notify.")
            if not self.hass.services.has_service("notify", service):
                _LOGGER.warning("Meldedienst notify.%s ist nicht vorhanden", service)
                continue
            try:
                await self.hass.services.async_call("notify", service, payload)
            except Exception:  # noqa: BLE001 - Meldung darf den Abruf nicht stoppen
                _LOGGER.exception("Meldung über notify.%s fehlgeschlagen", service)
