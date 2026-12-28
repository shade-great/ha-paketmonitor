"""Lesender IMAP-Zugriff. Läuft im Executor, da imaplib blockiert."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from email import message_from_bytes, policy
from email.utils import parsedate_to_datetime
import imaplib
import re
import ssl
import time

from .parser import is_candidate

TIMEOUT = 20
MAX_BYTES = 500_000
HEADER_BATCH = 100  # Kopfzeilen je Anfrage
TIME_BUDGET = 60  # Sekunden je Durchgang, danach geht es im nächsten weiter
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class CannotConnect(Exception):
    """Server nicht erreichbar."""


class InvalidAuth(Exception):
    """Anmeldung abgelehnt."""


class FolderNotFound(Exception):
    """Ordner existiert nicht."""


@dataclass
class FetchResult:
    """Neue Mails samt Lesezeichen für den nächsten Abruf."""

    mails: list[tuple[datetime, bytes, int]]  # Eingang, Mail, UID
    uidvalidity: str
    last_uid: int
    more: bool = False  # Zeitbudget erreicht, es gibt noch weitere Mails
    checked: int = 0


def _utf7(folder: str) -> str:
    """Kodiert Ordnernamen mit Umlauten (IMAP modified UTF-7)."""
    out, buffer = [], ""

    def flush() -> None:
        nonlocal buffer
        if buffer:
            data = buffer.encode("utf-7").decode("ascii")
            out.append("&" + data[1:].rstrip("-").replace("/", ",") + "-")
            buffer = ""

    for char in folder:
        if " " <= char <= "~":
            flush()
            out.append("&-" if char == "&" else char)
        else:
            buffer += char
    flush()
    return "".join(out)


def _open(
    server: str, port: int, user: str, password: str, folder: str
) -> imaplib.IMAP4_SSL:
    try:
        client = imaplib.IMAP4_SSL(
            server, port, ssl_context=ssl.create_default_context(), timeout=TIMEOUT
        )
    except (OSError, imaplib.IMAP4.error) as err:
        raise CannotConnect(str(err)) from err
    try:
        try:
            if user.isascii() and password.isascii():
                client.login(user, password)
            else:  # LOGIN kennt keine Umlaute
                client.authenticate(
                    "PLAIN", lambda _: f"\0{user}\0{password}".encode()
                )
        except imaplib.IMAP4.abort as err:
            raise CannotConnect(str(err)) from err
        except imaplib.IMAP4.error as err:
            raise InvalidAuth from err
        quoted = _utf7(folder).replace("\\", "\\\\").replace('"', '\\"')
        # readonly: am Postfach wird nie etwas verändert
        if client.select(f'"{quoted}"', readonly=True)[0] != "OK":
            raise FolderNotFound
    except (OSError, imaplib.IMAP4.error) as err:
        _close(client)
        raise CannotConnect(str(err)) from err
    except Exception:
        _close(client)
        raise
    return client


def _close(client: imaplib.IMAP4_SSL) -> None:
    try:
        client.logout()
    except (OSError, imaplib.IMAP4.error):
        pass


def check_login(server: str, port: int, user: str, password: str, folder: str) -> None:
    """Prüft die Zugangsdaten für den Einrichtungsdialog."""
    _close(_open(server, port, user, password, folder))


def _payload(data: list) -> bytes:
    return next((item[1] for item in data if isinstance(item, tuple)), b"")


def _headers(data: list) -> dict[int, bytes]:
    """Ordnet die Kopfzeilen einer Sammelantwort ihren UIDs zu."""
    result = {}
    for i, item in enumerate(data):
        if not isinstance(item, tuple):
            continue
        # Die UID steht vor oder nach dem Inhalt, je nach Server
        after = data[i + 1] if i + 1 < len(data) and isinstance(data[i + 1], bytes) else b""
        if match := re.search(rb"UID (\d+)", item[0]) or re.search(rb"UID (\d+)", after):
            result[int(match.group(1))] = item[1]
    return result


def _received(raw: bytes) -> datetime:
    msg = message_from_bytes(raw, policy=policy.compat32)
    try:
        when = parsedate_to_datetime(str(msg.get("Date")))
        return when if when.tzinfo else when.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return datetime.now(UTC)


def fetch_new(
    server: str,
    port: int,
    user: str,
    password: str,
    folder: str,
    since: date,
    uidvalidity: str | None,
    last_uid: int,
) -> FetchResult:
    """Holt neue Mails. Nur mögliche Versandmails werden ganz geladen."""
    client = _open(server, port, user, password, folder)
    try:
        current = (client.response("UIDVALIDITY")[1] or [None])[0]
        validity = current.decode() if isinstance(current, bytes) else "0"
        if validity != uidvalidity:
            last_uid = 0  # Postfach neu aufgebaut: von vorn beginnen

        if last_uid:
            criteria = ["UID", f"{last_uid + 1}:*"]
        else:
            criteria = ["SINCE", f"{since.day:02d}-{MONTHS[since.month - 1]}-{since.year}"]
        status, data = client.uid("SEARCH", *criteria)
        if status != "OK":
            raise CannotConnect("Suche abgelehnt")
        # „n:*“ liefert immer mindestens die letzte Mail, daher filtern
        uids = sorted(u for u in map(int, (data[0] or b"").split()) if u > last_uid)

        mails: list[tuple[datetime, bytes, int]] = []
        deadline = time.monotonic() + TIME_BUDGET
        done = last_uid
        checked = 0
        for start in range(0, len(uids), HEADER_BATCH):
            batch = uids[start : start + HEADER_BATCH]
            _, data = client.uid(
                "FETCH",
                ",".join(map(str, batch)),
                "(UID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])",
            )
            headers = _headers(data)
            for uid in batch:
                msg = message_from_bytes(headers.get(uid, b""), policy=policy.default)
                subject = re.sub(r"\s+", " ", str(msg.get("Subject", "")))
                if is_candidate(str(msg.get("From", "")), subject):
                    # Mindestens eine Mail je Durchgang, sonst ginge es nie weiter
                    if mails and time.monotonic() > deadline:
                        break
                    _, full = client.uid(
                        "FETCH", str(uid), f"(BODY.PEEK[]<0.{MAX_BYTES}>)"
                    )
                    if raw := _payload(full):
                        mails.append((_received(raw), raw, uid))
                done = uid
                checked += 1
            else:
                continue
            break
        mails.sort(key=lambda item: item[0])
        return FetchResult(mails, validity, done, checked < len(uids), checked)
    except (OSError, imaplib.IMAP4.error) as err:
        raise CannotConnect(str(err)) from err
    finally:
        _close(client)
