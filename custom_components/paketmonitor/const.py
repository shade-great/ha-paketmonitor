"""Konstanten für den Paketmonitor."""

from __future__ import annotations

DOMAIN = "paketmonitor"

CONF_PROVIDER = "provider"
CONF_SERVER = "server"
CONF_FOLDER = "folder"
CONF_INTERVAL = "interval"
CONF_LOOKBACK = "lookback"
CONF_ARCHIVE_AFTER = "archive_after"
CONF_ARCHIVE_DAYS = "archive_days"
CONF_CARRIERS = "carriers"
CONF_NOTIFY = "notify"
CONF_EVENTS = "events"

DEFAULT_FOLDER = "INBOX"
DEFAULT_PORT = 993
DEFAULT_INTERVAL = 10  # Minuten
DEFAULT_LOOKBACK = 14  # Tage, nur für den ersten Abruf
DEFAULT_ARCHIVE_AFTER = 1  # Tage nach der Zustellung bis zum Archiv
DEFAULT_ARCHIVE_DAYS = 90  # Aufbewahrung im Archiv
ORDER_STALE_DAYS = 60  # Bestellungen dürfen länger ohne neue Mail bleiben
ANNOUNCE_HOUR = 7  # „Kommt heute“ ohne neue Mail nicht mitten in der Nacht melden
PARSER_VERSION = 2  # erhöht: vorhandene Mails werden einmal nachgelesen
MAX_ARCHIVE = 200  # Obergrenze, damit die Übersicht schnell bleibt
STALE_DAYS = 21  # Pakete ohne neue Mail wandern danach ins Archiv

STATUS_ORDERED = "bestellt"
STATUS_TRANSIT = "unterwegs"
STATUS_TODAY = "heute"
STATUS_PICKUP = "abholbereit"
STATUS_PROBLEM = "problem"
STATUS_DELIVERED = "zugestellt"
STATUS_CANCELLED = "storniert"
STATUS_INFO = "info"  # nur Zusatzangaben, etwa ein gewählter Ablageort

STATUS_TEXT = {
    STATUS_ORDERED: "bestellt",
    STATUS_TRANSIT: "unterwegs",
    STATUS_TODAY: "kommt heute",
    STATUS_PICKUP: "liegt zur Abholung bereit",
    STATUS_PROBLEM: "hat ein Zustellproblem",
    STATUS_DELIVERED: "zugestellt",
}

NOTIFY_EVENTS = [
    STATUS_ORDERED,
    STATUS_TRANSIT,
    STATUS_TODAY,
    STATUS_PICKUP,
    STATUS_PROBLEM,
    STATUS_DELIVERED,
]
DEFAULT_EVENTS = [STATUS_TODAY, STATUS_PICKUP, STATUS_PROBLEM, STATUS_DELIVERED]

CARRIERS = {
    "dhl": "DHL",
    "hermes": "Hermes",
    "dpd": "DPD",
    "gls": "GLS",
    "ups": "UPS",
    "fedex": "FedEx",
    "amazon": "Amazon",
    "shop": "Online-Shop",
}
