"""Mailanbieter für den Einrichtungsdialog."""

from __future__ import annotations

from dataclasses import dataclass

OTHER = "andere"
MICROSOFT = "microsoft"


@dataclass(frozen=True)
class Provider:
    """Zugangsdaten und Anleitung eines Anbieters."""

    name: str
    server: str
    hint: str
    hint_en: str
    domains: tuple[str, ...] = ()
    own_domains: bool = False  # Kunden nutzen dort auch eigene Domains
    strip_spaces: bool = False  # App-Passwort wird mit Leerzeichen angezeigt


PROVIDERS = {
    "gmail": Provider(
        "Gmail",
        "imap.gmail.com",
        "Gmail verlangt ein **App-Passwort**. Dafür muss die Bestätigung in zwei Schritten aktiv sein. "
        "Erstellen kannst du es unter [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).",
        "Gmail needs an **app password**, which requires 2-step verification. "
        "Create it at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).",
        ("gmail.com", "googlemail.com"),
        own_domains=True,
        strip_spaces=True,
    ),
    "gmx": Provider(
        "GMX",
        "imap.gmx.net",
        "Erlaube zuerst im GMX-Postfach unter Einstellungen > **POP3/IMAP Abruf** den Zugriff. "
        "Ist die Zwei-Faktor-Anmeldung aktiv, brauchst du ein anwendungsspezifisches Passwort.",
        "First allow access in your GMX mailbox under Settings > **POP3/IMAP**. "
        "With two-factor sign-in you need an application-specific password.",
        ("gmx.de", "gmx.net", "gmx.at", "gmx.ch"),
    ),
    "webde": Provider(
        "WEB.DE",
        "imap.web.de",
        "Erlaube zuerst im WEB.DE-Postfach unter Einstellungen > **POP3/IMAP Abruf** den Zugriff. "
        "Ist die Zwei-Faktor-Anmeldung aktiv, brauchst du ein anwendungsspezifisches Passwort.",
        "First allow access in your WEB.DE mailbox under Settings > **POP3/IMAP**. "
        "With two-factor sign-in you need an application-specific password.",
        ("web.de",),
    ),
    "telekom": Provider(
        "Telekom (T-Online)",
        "secureimap.t-online.de",
        "Verwende das **Passwort für E-Mail-Programme**, nicht das Passwort vom Telekom Login. "
        "Du legst es im Telekom-Kundencenter oder im E-Mail Center fest.",
        "Use the **password for email programs** (Passwort für E-Mail-Programme), not your Telekom login password.",
        ("t-online.de", "magenta.de"),
    ),
    "icloud": Provider(
        "Apple iCloud",
        "imap.mail.me.com",
        "iCloud verlangt ein **app-spezifisches Passwort**. "
        "Erstellen kannst du es unter [account.apple.com](https://account.apple.com).",
        "iCloud needs an **app-specific password**. Create it at [account.apple.com](https://account.apple.com).",
        ("icloud.com", "me.com", "mac.com"),
        own_domains=True,
    ),
    "yahoo": Provider(
        "Yahoo",
        "imap.mail.yahoo.com",
        "Yahoo verlangt ein **App-Passwort**. Du erstellst es in den Kontoeinstellungen unter Sicherheit.",
        "Yahoo needs an **app password**. Create it in your account security settings.",
        ("yahoo.de", "yahoo.com", "ymail.com"),
        strip_spaces=True,
    ),
    "freenet": Provider(
        "freenet",
        "mx.freenet.de",
        "Aktiviere zuerst im freenet-Postfach unter Einstellungen > **POP3/IMAP/SMTP** den Zugriff. "
        "Danach gilt dein normales Mail-Passwort.",
        "First enable access in your freenet mailbox under Settings > **POP3/IMAP/SMTP**. "
        "Then use your normal mail password.",
        ("freenet.de",),
    ),
    "vodafone": Provider(
        "Vodafone (Arcor, Kabelmail)",
        "imap.vodafonemail.de",
        "Verwende das **E-Mail-Passwort** deines Postfachs, nicht das Passwort von MeinVodafone.",
        "Use the **email password** of your mailbox, not your MeinVodafone password.",
        ("vodafonemail.de", "arcor.de", "kabelmail.de"),
    ),
    "ionos": Provider(
        "IONOS (1&1)",
        "imap.ionos.de",
        "Verwende das Passwort des **E-Mail-Postfachs**, nicht das deines IONOS-Kundenkontos.",
        "Use the password of the **mailbox**, not the one of your IONOS account.",
        own_domains=True,
    ),
    "mailbox": Provider(
        "mailbox.org",
        "imap.mailbox.org",
        "Verwende dein Mail-Passwort. Ist die Zwei-Faktor-Anmeldung aktiv, kann ein eigenes App-Passwort nötig sein.",
        "Use your mail password. With two-factor sign-in you may need a separate app password.",
        ("mailbox.org",),
        own_domains=True,
    ),
    "posteo": Provider(
        "Posteo",
        "posteo.de",
        "Verwende dein normales Posteo-Passwort.",
        "Use your normal Posteo password.",
        ("posteo.de", "posteo.net"),
    ),
    OTHER: Provider(
        "",
        "",
        "Du brauchst einen Anbieter mit **IMAP-Zugang**. Den Server trägst du im nächsten Schritt ein.",
        "Your provider needs to offer **IMAP access**. You enter the server in the next step.",
        own_domains=True,
    ),
}

BY_DOMAIN = {domain: key for key, p in PROVIDERS.items() for domain in p.domains}
BY_SERVER = {p.server: key for key, p in PROVIDERS.items() if p.server}

_MICROSOFT_NAMES = ("hotmail", "outlook", "live", "msn")


def is_microsoft(domain: str) -> bool:
    """Private Microsoft-Postfächer erlauben keine Anmeldung mit Passwort."""
    return domain.split(".")[0] in _MICROSOFT_NAMES


def clean_password(password: str, server: str) -> str:
    """Entfernt Leerzeichen, die der Anbieter nur zur Anzeige einfügt."""
    key = BY_SERVER.get(server)
    if key and PROVIDERS[key].strip_spaces:
        return "".join(password.split())
    return password
