"""Erkennt Versandmails und liest Paketdienst, Status und Details aus.

Bewusst ohne Abhängigkeit zu Home Assistant, damit neue Mailformate
schnell ergänzt und getestet werden können.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import parseaddr
from html import unescape
import re

from .const import (
    STATUS_CANCELLED,
    STATUS_DELIVERED,
    STATUS_INFO,
    STATUS_ORDERED,
    STATUS_PICKUP,
    STATUS_PROBLEM,
    STATUS_TODAY,
    STATUS_TRANSIT,
)

# Absenderdomains je Paketdienst. Verglichen wird die Domain samt Subdomains.
DOMAINS = {
    "dhl.de": "dhl",
    "dhl.com": "dhl",
    "deutschepost.de": "dhl",
    "myhermes.de": "hermes",
    "hermesworld.com": "hermes",
    "dpd.de": "dpd",
    "dpd.com": "dpd",
    "gls-pakete.de": "gls",
    "gls-group.eu": "gls",
    "gls-group.com": "gls",
    "ups.com": "ups",
    "fedex.com": "fedex",
    "amazon.de": "amazon",
    "amazon.com": "amazon",
}

MAX_TEXT = 60_000  # mehr Text enthält keine Versandangaben
MAX_HTML = 400_000

FORWARD_PREFIX = re.compile(r"^\s*(?:(?:wg|fw|fwd|wtr)\s*:\s*)+", re.I)
FORWARD_FROM = re.compile(
    r"^[ \t>*]*(?:von|from)\s*:[ \t*]*(.*(?:\n[^\n:]*)?@[^\n]*)$", re.I | re.M
)
ADDRESS = re.compile(r"[\w.+-]{1,64}@([\w-]+(?:\.[\w-]+)+)")

# Mails der Paketdienste, die keinen Paketstatus enthalten
IGNORE = re.compile(
    r"einlieferungsbeleg|benachrichtigungsfunktion|e-?mail-adresse best|"
    r"newsletter|passwort|rechnung|umfrage|bewert|r(?:ü|ue)cksendung",
    re.I,
)
# Bestätigung eines gewählten Ablageorts: kein neuer Status, nur der Ort zählt
INFO = re.compile(r"abstell-okay erteilt|wunschablageort erfolgreich gebucht", re.I)

# Bestellbestätigungen, am Betreff erkannt
ORDER_STRICT = re.compile(
    r"^bestellt\b|(?:bestell|auftrags)best(?:ä|ae)tigung|order confirm|"
    r"best(?:ä|ae)tigung (?:ihrer|deiner|zu ihrer|zu deiner|der) bestellung",
    re.I,
)
ORDER = re.compile(
    ORDER_STRICT.pattern + r"|dank\w* f(?:ü|ue)r (?:ihre|deine|die) bestellung|"
    r"(?:ihre|deine) bestellung (?:bei|vom|nr|#|\d|ist (?:bei uns )?eingegangen|"
    r"(?:wurde |ist )?(?:best(?:ä|ae)tigt|aufgegeben))|bestelleingang|"
    r"(?:haben|wir) (?:ihre|deine) bestellung erhalten",
    re.I,
)
# Statusmails, die ein Shop selbst verschickt. Bewusst nur mit „Bestellung“, denn
# „Ihre Sendung …“ von unbekannten Absendern ist eine verbreitete Betrugsmasche.
SHOP_SUBJECT = re.compile(
    r"\b(?:ihre?|deine?|your)\b.{0,30}\b(?:bestellung|auftrag|order)\b|"
    r"\b(?:bestellung|auftrag|order)\b.{0,30}\d{4}",
    re.I,
)
SHOP_NOISE = re.compile(
    r"\b(?:geb\w*|bewert\w*|feedback|gutschein\w*|rabatt\w*|sparen|spare|n(?:ä|ae)chste\w*|"
    r"warenkorb|vergessen|angebot\w*|zahlung\w*|r(?:ü|ue)ck\w*|retoure\w*)\b|%|€",
    re.I,
)
SHOP_NAME_NOISE = re.compile(
    r"\b(?:kundenservice|kundendienst|customer service|service|support|team|online-?shop|"
    r"onlineshop|shop|versand|bestellung|no-?reply|info|ihr|dein|gmbh|ag|se|kg|co|ug|e\.k)\b\.?|[&|]",
    re.I,
)
# Paketdienst im Namen, aber fremde Domain: Fälschung
FAKE_CARRIER = re.compile(r"\b(?:dhl|hermes|dpd|gls|ups|fedex|amazon|deutsche post)\b", re.I)
ORDER_NUMBER = re.compile(
    r"(?:bestell|auftrags|order)[\s-]?(?:nummer|nr|no|number|id)\b[.:#\s]*([A-Z0-9][A-Z0-9-]{4,24})|"
    r"(?:bestellung|auftrag|order)\s*(?:nr\.?|#|:)?\s*#?([A-Z]{0,4}-?\d[\d-]{4,20})",
    re.I,
)

# Reihenfolge ist wichtig: der erste Treffer gewinnt.
RULES: list[tuple[str, re.Pattern[str]]] = [
    (STATUS_CANCELLED, re.compile(r"\bstorniert", re.I)),
    (
        STATUS_PROBLEM,
        re.compile(
            r"nicht zugestellt|konnte\w* nicht|zustellversuch|nicht angetroffen|"
            r"verz(?:ö|oe)ger|versp(?:ä|ae)t|zustellhindernis|zur(?:ü|ue)ckgesendet|"
            r"zur(?:ü|ue)ck an den absender|zustellung nicht m(?:ö|oe)glich",
            re.I,
        ),
    ),
    (
        STATUS_PICKUP,
        re.compile(
            r"abholbereit|zur abholung|abholung bereit|kann abgeholt werden|"
            r"liegt in (?:der|ihrer|deiner) (?:filiale|packstation)|"
            r"(?:im|in den) paketshop (?:bereit|abgegeben|zugestellt)",
            re.I,
        ),
    ),
    # „wird in wenigen Tagen zugestellt“ ist noch keine Zustellung
    (
        STATUS_TRANSIT,
        re.compile(
            r"(?:wird|werden)\b[^.!\n]{0,60}(?:tagen|werktagen|morgen|k(?:ü|ue)rze|"
            r"gew(?:ü|ue)nschten ort)[^.!\n]{0,30}(?:zugestellt|abgestellt|geliefert)|"
            r"morgen f(?:ü|ue)r die zustellung",
            re.I,
        ),
    ),
    (
        STATUS_TODAY,
        re.compile(
            r"kommt heute|heute zugestellt|in zustellung|zustellung heute|"
            r"wird heute|heute geliefert|out for delivery|"
            r"zwischen \d{1,2}[:.]\d\d und \d{1,2}[:.]\d\d uhr kommt|"
            r"kommt (?:ihr|dein)\w* .{0,20}paket heute",
            re.I,
        ),
    ),
    (
        STATUS_DELIVERED,
        re.compile(
            r"^geliefert\b|\bzugestellt\b|erfolgreiche \w*zustellung|"
            r"zustellung erfolgreich|abstellung .{0,40}erfolgt|"
            r"liegt am gew(?:ü|ue)nschten ablageort|zustellbenachrichtigung|"
            r"wurde (?:\w+ ){0,3}(?:geliefert|abgestellt|abgegeben)|\bdelivered\b",
            re.I,
        ),
    ),
    (
        STATUS_TRANSIT,
        re.compile(
            r"unterwegs|versendet|versandt|auf dem weg|versandbenachrichtigung|"
            r"sendungsbenachrichtigung|bald ist|(?:ü|ue)bergeben|"
            r"werktagen zu|\bshipped\b|on (?:the|its) way",
            re.I,
        ),
    ),
]

TRACKING = {
    "dhl": [
        r"(?:sendungsnummer|piececode|idc)\W{0,12}((?:JJD|JVGL|00340)?[0-9]{10,20})\b",
        r"\b(00340\d{15})\b",
        r"\b(JJD\d{12,20})\b",
    ],
    "hermes": [r"sendungsnummer\W{0,12}(H?\d{14,20})\b", r"\b(H\d{19})\b"],
    "dpd": [
        r"paketnummer[^\d\n]{0,20}(\d{14})\b",
        r"paketnummer\W*\n[^\n]*\n\s*(\d{14})\b",
        r"\b(0\d{13})\b",
    ],
    "gls": [r"(?:sendungsnummer|paketnummer)\W{0,12}([0-9A-Z]{8,14})\b"],
    "ups": [r"\b(1Z[0-9A-Z]{16})\b"],
    "fedex": [r"(?:sendungsnummer|tracking number|trackingnummer)\W{0,12}(\d{12,15})\b"],
    "amazon": [r"\b(\d{3}-\d{7}-\d{7})\b"],
}

SHOP = {
    "dhl": [r"^(?:ihre?|deine?) (.+?) (?:sendung|paket)\b"],
    "hermes": [
        r"(?:sendung|paket) von (.+?) (?:wurde|wird|ist|kommt)\b",
        r"(?:sendung|paket) von (.+?)$",
    ],
    "dpd": [r"versender\s*&\s*paketnummer:?\s*\n+\s*([^\n]+)\n"],
    "gls": [r"paket von(?: dem absender)?\s*\n+\s*([^\n]+?)\s*\n", r"paket von (.+?) (?:wurde|wird|ist)\b"],
    "ups": [r"^\s*von:?\s*\n?\s*([^\n@<]{2,60}?)\s*$"],
    "fedex": [r"^\s*(?:absender|von):?\s*\n?\s*([^\n@<]{2,60}?)\s*$"],
    "amazon": [],
}

MONTH_NAMES = r"jan|feb|m(?:ä|ae)r|apr|mai|jun|jul|aug|sep|okt|nov|dez"
MONTH_NO = {
    n: i
    for i, n in enumerate("jan feb mär apr mai jun jul aug sep okt nov dez".split(), 1)
} | {"maer": 3}
WEEKDAYS = "montag dienstag mittwoch donnerstag freitag samstag sonntag".split()
# Hinter diesen Wörtern steht eine Lieferangabe, nicht aber hinter „Lieferadresse“ usw.
ETA_ANCHOR = re.compile(
    r"voraussichtlich\w*|zustell(?:ung|tag|termin|datum|ung\w*)|ankunft|erwartet|eintreffen|"
    r"liefer(?:ung|termin|datum|tag|zeitraum|prognose)\b(?! an\b)|geliefert|kommt|"
    r"\barriving\b|delivery",
    re.I,
)
ETA_STOP = re.compile(
    r"bestelldatum|bestellt am|bestellung vom|rechnung|widerruf|r(?:ü|ue)ckgabe|"
    r"lieferadresse|lieferanschrift|zahlung",
    re.I,
)
ETA_DATE = re.compile(
    r"(\d{1,2})\.(?:\s*(\d{1,2})\.(?:\s*(\d{4}|\d{2})\b)?|\s*(" + MONTH_NAMES + r")[a-z]*\.?(?:\s+(\d{4}))?)",
    re.I,
)
ETA_RELATIVE = re.compile(r"\b((?:ü|ue)bermorgen|morgen|heute)\b", re.I)
ETA_WEEKDAY = re.compile(r"\b(" + "|".join(WEEKDAYS) + r")\b", re.I)
LEAD_TIME = re.compile(
    r"(?:lieferzeit|lieferfrist|versand|lieferung|zustellung|geliefert|innerhalb)[^\n\d]{0,60}\n*[^\n\d]{0,20}"
    r"(\d{1,2})(?:\s*(?:-|–|bis)\s*(\d{1,2}))?\s*(werktag|arbeitstag|tag|woche)",
    re.I,
)
WINDOW = re.compile(
    r"\b(\d{1,2}[:.]\d\d)\s*(?:uhr\s*)?(?:und|bis|-|–)\s*(\d{1,2}[:.]\d\d)\b", re.I
)


# Lieferort: zuerst beschriftete Angaben, dann Sätze über die Zustellung
PLACE_LABEL = re.compile(
    r"(?:ablageort|abstellort|zustellort|abgegeben bei|abholort)[ \t]*(?::[ \t]*\n*|\n+)[ \t]*"
    r"([^\n]{3,60})",
    re.I,
)
PLACE_VERB = re.compile(
    r"zugestellt|abgelegt|abgestellt|(?:ü|ue)bergeben|abgegeben|hinterlegt|liegt|bereit",
    re.I,
)
PLACE_ADVICE = re.compile(
    r"\b(?:k(?:ö|oe)nnen|kannst|m(?:ö|oe)cht\w*|w(?:ä|ae)hl\w*|wenn|falls|oder|nicht)\b", re.I
)
PLACE_WORDS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"packstation(?:\s+(\d{3}))?", re.I), "Packstation"),
    (re.compile(r"nachbar", re.I), "Nachbar"),
    (re.compile(r"paketshop", re.I), "Paketshop"),
    (re.compile(r"filiale", re.I), "Filiale"),
    (re.compile(r"briefkasten", re.I), "Briefkasten"),
    (re.compile(r"garage", re.I), "Garage"),
    (re.compile(r"carport", re.I), "Carport"),
    (re.compile(r"terrasse", re.I), "Terrasse"),
    (re.compile(r"hausflur", re.I), "Hausflur"),
    (re.compile(r"hinterhaus|hintereingang", re.I), "Hintereingang"),
    (re.compile(r"haust(?:ü|ue)r", re.I), "Haustür"),
    (re.compile(r"pers(?:ö|oe)nlich", re.I), "Persönlich übergeben"),
    (re.compile(r"wunsch-?\s?ort|gew(?:ü|ue)nschten? (?:ablage)?ort|ablageort", re.I), "Wunschort"),
]
DELIVERED_AT = re.compile(r"\bum (\d{1,2}[:.]\d\d)\s*uhr", re.I)
FORWARD_DATE = re.compile(
    r"^[ \t>*]*(?:gesendet|sent|datum|date)[ \t*]*:[ \t*]*\n{0,2}([^\n]+)", re.I | re.M
)
# Schreibweisen je nach Mailprogramm: 23. Dezember 2026, December 23, 2026, 23.12.2026, 2026-12-23
DATE_FORMS = (
    re.compile(r"\b(?P<d>\d{1,2})\.?\s+(?P<m>[a-zä]{3,9})\.?,?\s+(?P<y>\d{4})", re.I),
    re.compile(r"\b(?P<m>[a-zä]{3,9})\.?\s+(?P<d>\d{1,2}),?\s+(?P<y>\d{4})", re.I),
    re.compile(r"\b(?P<d>\d{1,2})\.(?P<m>\d{1,2})\.(?P<y>\d{4})"),
    re.compile(r"\b(?P<y>\d{4})-(?P<m>\d\d)-(?P<d>\d\d)"),
)
CLOCK = re.compile(r"\b(\d{1,2}):(\d\d)(?::\d\d)?\s*([ap]m\b)?", re.I)
MONTHS = MONTH_NO | {"mar": 3, "may": 5, "oct": 10, "dec": 12}


@dataclass
class ShippingMail:
    """Ergebnis einer ausgewerteten Mail."""

    carrier: str
    status: str
    when: datetime
    title: str
    tracking: str | None = None
    orders: list[str] = field(default_factory=list)
    eta: str | None = None
    eta_end: str | None = None  # Ende eines Lieferzeitraums
    window: str | None = None
    several: bool = False
    place: str | None = None
    city: str | None = None  # Ort der Lieferadresse, falls nichts Genaueres genannt ist
    delivered_time: str | None = None  # nur wenn die Mail die Uhrzeit nennt
    text: str = ""


def carrier_from_domain(domain: str) -> str | None:
    """Ordnet eine Domain einem Paketdienst zu (keine Teilstring-Suche)."""
    domain = domain.lower().strip(".")
    for known, carrier in DOMAINS.items():
        if domain == known or domain.endswith("." + known):
            return carrier
    return None


def carrier_from_address(value: str) -> str | None:
    """Liest den Paketdienst aus einer Absenderangabe."""
    address = parseaddr(value)[1]
    return carrier_from_domain(address.rpartition("@")[2]) if "@" in address else None


def is_candidate(sender: str, subject: str) -> bool:
    """Schnelle Vorprüfung anhand der Kopfzeilen."""
    subject = subject or ""
    return (
        carrier_from_address(sender) is not None
        or bool(FORWARD_PREFIX.match(subject))
        or _shop_status(subject) is not None
    )


def html_to_text(html: str) -> str:
    """Wandelt HTML in schlichten Text um und behält Zeilenumbrüche."""
    html = re.sub(r"(?is)<(script|style|head)\b.*?</\1\s*>", " ", html)
    html = re.sub(r"(?i)<br\s*/?>|</(?:p|div|tr|td|li|h\d|table)\s*>", "\n", html)
    return unescape(re.sub(r"<[^<>]*>", "", html))


def clean(text: str) -> str:
    """Entfernt unsichtbare Füllzeichen und überflüssige Leerräume."""
    text = re.sub(r"[\u00ad\u034f\u061c\u200b-\u200f\u2060\ufeff]", "", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r" ?\n ?(?:\n ?)+", "\n\n", text).strip()


def _bodies(msg: EmailMessage) -> tuple[str, str]:
    """Liefert (Text, Linkadressen) einer Mail."""
    plain, html = "", ""
    for part in msg.walk():
        if part.is_multipart() or part.get_filename():
            continue
        kind = part.get_content_type()
        if kind not in ("text/plain", "text/html"):
            continue
        try:
            content = part.get_content()
        except (LookupError, ValueError):
            raw = part.get_payload(decode=True) or b""
            content = raw.decode("utf-8", "replace")
        if kind == "text/plain" and not plain:
            plain = content
        elif kind == "text/html" and not html:
            html = content
    html = html[:MAX_HTML]
    links = "\n".join(re.findall(r'(?i)href\s*=\s*["\']([^"\']+)', html))
    text = clean(plain[:MAX_TEXT])
    if len(text) < 40 and html:
        text = clean(html_to_text(html))[:MAX_TEXT]
    return text, unescape(links)


def _first(patterns: list[str], text: str) -> str | None:
    for pattern in patterns:
        if match := re.search(pattern, text, re.I | re.M):
            return match.group(1).strip()
    return None


def _status(subject: str, body: str) -> str | None:
    """Der Betreff zählt zuerst, der Text nur ersatzweise."""
    for text in (subject, body[:1500]):
        for status, pattern in RULES:
            if pattern.search(text):
                return status
    return None


def _shorten(title: str) -> str:
    """Kürzt den Titel und entfernt doppelte Namen („ACME ACME“)."""
    title = re.sub(r"\s+", " ", title).strip(" .,:;\"'„“”»«")
    title = re.sub(r"^(.{2,}) \1$", r"\1", title)
    return title[:60]


def _amazon_title(subject: str) -> tuple[str, bool]:
    match = re.search(r"[„“\"](.+?)[“”\"]", subject)
    title = match.group(1).rstrip(". …") if match else ""
    return title, bool(re.search(r"und \d+ weitere", subject, re.I))


def _shop_status(subject: str) -> str | None:
    """Status einer Mail, die direkt vom Shop kommt. Zählt nur der Betreff."""
    if ORDER_STRICT.search(subject) and "storniert" not in subject.lower():
        return STATUS_ORDERED
    if SHOP_NOISE.search(subject) or IGNORE.search(subject):
        return None
    if SHOP_SUBJECT.search(subject):
        for status, pattern in RULES:
            if pattern.search(subject):
                return status
    return STATUS_ORDERED if ORDER.search(subject) else None


def _shop_name(sender: str) -> str:
    """Name des Shops aus dem Absender, ersatzweise aus der Domain."""
    name, address = parseaddr(sender)
    name = re.sub(r"\s+", " ", SHOP_NAME_NOISE.sub(" ", name)).strip(" .,-_'\"")
    if len(name) >= 3 and "@" not in name:
        return re.sub(r"\.(?:de|com|net|shop|eu)$", "", name, flags=re.I)
    parts = address.rpartition("@")[2].split(".")
    return parts[-2].capitalize() if len(parts) >= 2 else ""


def _add_workdays(day: date, count: int) -> date:
    while count > 0:
        day += timedelta(days=1)
        count -= day.weekday() < 5
    return day


def _dates(chunk: str, today: date) -> list[date]:
    """Alle Datumsangaben eines Abschnitts in lesbarer Reihenfolge."""
    found: list[tuple[int, date]] = []
    for m in ETA_DATE.finditer(chunk):
        day, number, year, name, year2 = m.groups()
        month = int(number) if number else MONTH_NO.get(name.lower())
        year = year or year2
        try:
            value = date(
                (int(year) + (2000 if len(year) == 2 else 0)) if year else today.year,
                month or 0,
                int(day),
            )
            # Jahreswechsel: Mail im Dezember, Lieferung im Januar
            if not year and value < today - timedelta(days=60):
                value = value.replace(year=value.year + 1)
        except ValueError:
            continue
        # „28.–30. Dezember“: der erste Tag steht ohne Monat davor
        if short := re.search(r"\b(\d{1,2})\.?\s*(?:-|–|bis)\s*(?:\w+,?\s*)?$", chunk[: m.start()]):
            try:
                start = value.replace(day=int(short.group(1)))
                if start > value:  # Monatswechsel
                    previous = value.replace(day=1) - timedelta(days=1)
                    start = previous.replace(day=int(short.group(1)))
                found.append((short.start(), start))
            except ValueError:
                pass
        found.append((m.start(), value))
    return [value for _, value in sorted(found)]


def _delivery(text: str, when: datetime) -> tuple[str | None, str | None]:
    """Liefertag oder Lieferzeitraum aus dem Text."""
    today = when.date()

    def valid(day: date) -> bool:
        return today <= day <= today + timedelta(days=200)

    for anchor in ETA_ANCHOR.finditer(text[:6000]):
        chunk = text[anchor.end() : anchor.end() + 110]
        if stop := ETA_STOP.search(chunk):
            chunk = chunk[: stop.start()]
        days = _dates(chunk, today)
        if days and valid(days[0]):
            end = None
            if len(days) > 1 and timedelta(0) < days[1] - days[0] <= timedelta(days=45):
                hits = list(ETA_DATE.finditer(chunk))
                between = chunk[hits[0].end() : hits[1].start()] if len(hits) > 1 else "-"
                if re.search(r"-|–|\bbis\b|\bund\b", between) and "\n\n" not in between:
                    end = days[1].isoformat()
            return days[0].isoformat(), end
        if days:
            continue
        near = chunk[:45]
        if match := ETA_RELATIVE.search(near):
            word = match.group(1).lower()
            offset = 0 if word == "heute" else 1 if word == "morgen" else 2
            return (today + timedelta(days=offset)).isoformat(), None
        if match := ETA_WEEKDAY.search(near):
            ahead = (WEEKDAYS.index(match.group(1).lower()) - today.weekday()) % 7 or 7
            return (today + timedelta(days=ahead)).isoformat(), None

    if match := LEAD_TIME.search(text[:6000]):
        low, high = int(match.group(1)), int(match.group(2) or match.group(1))
        unit = match.group(3).lower()

        def add(n: int) -> date:
            if unit in ("werktag", "arbeitstag"):
                return _add_workdays(today, n)
            return today + timedelta(days=n * (7 if unit == "woche" else 1))

        if 0 < low <= high <= 60:
            return add(low).isoformat(), add(high).isoformat() if high > low else None
    return None, None


# Amazon nennt den Empfänger als „Name – Ort“ direkt über der Bestellnummer
CITY = re.compile(
    r"^[^\n–—]{1,60}?[ ][–—-][ ]+([A-ZÄÖÜ][^\n\d]{1,40}?)[ ]*\n+[ ]*Bestell(?:nr|nummer)\b", re.M
)


def _place(text: str) -> str | None:
    """Liest den Lieferort. Adressen und Datumsangaben werden nie übernommen."""
    if match := PLACE_LABEL.search(text):
        value = match.group(1).strip(" .,:;*")
        if not re.search(r"\d|@|http", value) and len(value.split()) <= 5:
            value = re.sub(r"(?i)t(?:ue)r\b", "tür", value)
            return value[:1].upper() + value[1:]
    for sentence in re.split(r"(?<=[.!?])\s+|\n{2,}", text[:3000]):
        if not PLACE_VERB.search(sentence) or PLACE_ADVICE.search(sentence):
            continue
        for pattern, name in PLACE_WORDS:
            if match := pattern.search(sentence):
                number = match.group(1) if match.groups() else None
                return f"{name} {number}" if number else name
    return None


def _original_date(text: str, when: datetime) -> datetime:
    """Zeitpunkt der ursprünglichen Mail, falls sie erst später weitergeleitet wurde.

    Kleine Abweichungen bleiben unbeachtet, da die Zeitzone im Kopf fehlt.
    """
    head = FORWARD_DATE.search(text[:3000])
    if not head or not (clock := CLOCK.search(head.group(1))):
        return when
    hour, minute = int(clock.group(1)), int(clock.group(2))
    if half := (clock.group(3) or "").lower():
        hour = hour % 12 + (12 if half == "pm" else 0)
    for form in DATE_FORMS:
        if not (match := form.search(head.group(1))):
            continue
        name = match["m"].lower()
        month = int(name) if name.isdigit() else MONTHS.get(name.replace("ae", "ä")[:3])
        try:
            sent = datetime(
                int(match["y"]), month or 0, int(match["d"]), hour, minute, tzinfo=when.tzinfo
            )
        except ValueError:
            continue
        return sent if sent < when - timedelta(hours=12) else when
    return when


def parse_mail(raw: bytes, when: datetime) -> ShippingMail | None:
    """Wertet eine Mail aus. None, wenn es keine Versandmail ist."""
    msg = message_from_bytes(raw, policy=policy.default)
    subject = clean(str(msg.get("Subject", ""))).replace("\n", " ")
    text, links = _bodies(msg)  # type: ignore[arg-type]

    sender = str(msg.get("From", ""))
    carrier = carrier_from_address(sender)
    forwarded = FORWARD_PREFIX.match(subject)
    subject = FORWARD_PREFIX.sub("", subject)
    if carrier is None and forwarded:
        # Weitergeleitet: der echte Absender steht im Kopf des Textes
        if (head := FORWARD_FROM.search(text[:3000])) and (
            address := ADDRESS.search(head.group(1))
        ):
            sender = re.sub(r"\s+", " ", head.group(1)).strip(" *")
            carrier = carrier_from_domain(address.group(1))
        else:
            sender = ""  # ohne Kopfzeile ist der Shop nicht bekannt
        when = _original_date(text, when)
        # Kopf der Weiterleitung entfernen, er stört die Erkennung
        text = re.sub(
            r"(?ims)\A.*?^[ \t>*]*(?:betreff|subject)\s*:[^\n]*\n", "", text, count=1
        ).strip()
    if carrier is None:
        status = _shop_status(subject)
        if status is None or FAKE_CARRIER.search(sender):
            return None
        if not (shop := _shop_name(sender)):
            return None
        carrier = "shop"
    elif carrier == "amazon" and re.match(r"bestellt\b", subject, re.I):
        status = STATUS_ORDERED
    elif IGNORE.search(subject):
        return None
    else:
        status = STATUS_INFO if INFO.search(subject) else _status(subject, text)
    if status is None:
        return None

    several = False
    if carrier == "amazon":
        title, several = _amazon_title(subject)
        if not title:
            return None
    elif carrier == "shop":
        title = shop
    else:
        title = _first(SHOP[carrier], subject) or _first(SHOP[carrier], text) or ""

    orders: list[str] = []
    tracking = None
    if carrier == "amazon":
        orders = list(
            dict.fromkeys(re.findall(TRACKING["amazon"][0], f"{text}\n{links}"))
        )
    elif carrier == "shop":
        for match in ORDER_NUMBER.finditer(f"{subject}\n{text[:4000]}"):
            number = (match.group(1) or match.group(2)).upper()
            if re.search(r"\d{3}", number):
                orders = [number]
                break
    else:
        tracking = _first(TRACKING[carrier], subject) or _first(
            TRACKING[carrier], f"{text}\n{links}"
        )

    eta, eta_end = _delivery(f"{subject}\n\n{text}", when)
    if status == STATUS_TODAY:
        eta, eta_end = when.date().isoformat(), None
    delivered = DELIVERED_AT.search(text[:2500]) if status == STATUS_DELIVERED else None
    window = WINDOW.search(subject) or WINDOW.search(text[:2500])
    city = CITY.search(text[:4000]) if carrier == "amazon" else None
    return ShippingMail(
        carrier=carrier,
        status=status,
        when=when,
        title=_shorten(title),
        tracking=tracking.upper() if tracking else None,
        orders=orders,
        eta=eta,
        eta_end=eta_end,
        city=city.group(1).strip() if city else None,
        window=(
            f"{window.group(1)}–{window.group(2)}".replace(".", ":")
            if window and status in (STATUS_TODAY, STATUS_TRANSIT, STATUS_ORDERED)
            else None
        ),
        several=several,
        place=_place(f"{subject}.\n\n{text}"),
        delivered_time=delivered.group(1).replace(".", ":") if delivered else None,
        text=subject[:140],
    )
