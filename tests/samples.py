"""Frei erfundene Beispielmails."""
from datetime import datetime, timedelta, UTC
from email.message import EmailMessage
from email.utils import format_datetime

def mail(sender, subject, text="", html=None, when=None):
    m = EmailMessage(); m["From"] = sender; m["To"] = "test@example.com"; m["Subject"] = subject
    m["Date"] = format_datetime(when or datetime.now(UTC))
    if text or not html: m.set_content(text or "-")
    if html: (m.add_alternative if text else m.set_content)(html, subtype="html")
    return m.as_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")

def fwd(sender, subject, text, when=None):
    d = when or datetime(2026, 5, 4, 10)
    M = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
    head = f"________________________________\nVon: {sender}\nGesendet: Montag, {d.day}. {M[d.month-1]} {d.year} {d:%H:%M}\nAn: test@example.com <test@example.com>\nBetreff: {subject}\n\n"
    return mail("Max Muster <max@example.org>", "WG: " + subject, head + text, when=when)

D = "DHL <paketankuendigung@dhl.de>"; H = "Hermes <noreply@paketankuendigung.myhermes.de>"
P = "DPD <noreply@service.dpd.de>"; G = "GLS Paket <no-reply@gls-pakete.de>"; A = "Amazon.de <{}@amazon.de>"
DN = "00340999999999999991"
# (Absender, Betreff, Text) -> Dienst, Status, Titel, Nummer
CASES = [
 ((D, "Ihre LAMPENWELT LAMPENWELT Sendung ist unterwegs", f"Hallo,\nSendungsnummer: {DN}\nVoraussichtliche Zustellung: Mittwoch, 06.05.2026"), "dhl unterwegs LAMPENWELT".split()+[DN]),
 ((D, "Ihre LAMPENWELT Sendung kommt heute - Jetzt Live verfolgen...", f"Sendungsnummer {DN}\nzwischen 10:00 und 12:30 Uhr"), "dhl heute LAMPENWELT".split()+[DN]),
 ((D, "Ihre LAMPENWELT Sendung liegt am gewünschten Ablageort", f"Zustellung erfolgreich\nSendungsnummer {DN}"), "dhl zugestellt LAMPENWELT".split()+[DN]),
 ((D, "Ihre LAMPENWELT Sendung liegt zur Abholung bereit", f"Sendungsnummer {DN}"), "dhl abholbereit LAMPENWELT".split()+[DN]),
 ((D, "Ihre LAMPENWELT Sendung konnte nicht zugestellt werden", f"Sendungsnummer {DN}"), "dhl problem LAMPENWELT".split()+[DN]),
 ((H, "Deine Hermes Sendung von Teeladen ist auf dem Weg", "Voraussichtliche Zustellung am\n\nSamstag, 09.05.2026\n\nSendungsnummer H1009999999999999999"), "hermes unterwegs Teeladen H1009999999999999999".split()),
 ((H, "Deine Sendung kommt heute.", "deine Sendung von Teeladen ist unterwegs und wird dir heute zugestellt.\n\nzwischen 10:00 und 11:00 Uhr\n\nSendungsnummer 09999999999991"), "hermes heute Teeladen 09999999999991".split()),
 ((H, "Erfolgreiche Haustürzustellung", "deine Sendung von Teeladen wurde erfolgreich an der Haustür zugestellt.\n\nSendungsnummer 09999999999991"), "hermes zugestellt Teeladen 09999999999991".split()),
 ((P, "Bald ist Ihr DPD Paket da", "Guten Tag,\nIhre Sendung stellen wir in 1-2 Werktagen zu.\n\nVersender & Paketnummer:\nMöbelhaus\n09999999999992\nEmpfänger:"), "dpd unterwegs Möbelhaus 09999999999992".split()),
 ((P, "Zwischen 10:19 und 11:19 Uhr kommt Ihr DPD Paket", "Versender & Paketnummer:\nMöbelhaus\n09999999999992\n"), "dpd heute Möbelhaus 09999999999992".split()),
 ((P, "Die Abstellung Ihres DPD Pakets ist erfolgt", "Versender & Paketnummer:\nMöbelhaus\n09999999999992\n"), "dpd zugestellt Möbelhaus 09999999999992".split()),
 ((G, "📦 Dein Paket wird in wenigen Tagen zugestellt", "dein Paket von\n\nRadladen\n\nwurde an GLS übergeben.\n\nVoraussichtliche Lieferung\nMontag, 4. Januar\nzwischen 09:15 und 11:00 Uhr\n\nSendungsnummer\n99999999905\n"), "gls unterwegs Radladen 99999999905".split()),
 ((G, "📦 Dein Paket wird an dem gewünschten Ort abgestellt", "dein Paket von dem Absender\n\nRadladen\n\nwird abgelegt. Sendungsnummer\n99999999905"), "gls unterwegs Radladen 99999999905".split()),
 ((G, "📦 Dein GLS Paket kommt heute!", "Sendungsnummer\n99999999905"), ["gls","heute","","99999999905"]),
 ((G, "📦 Dein Paket wurde an deinem Wunschort zugestellt", "Dein Paket von\n\nRadladen\n\nwurde zugestellt.\n\nSendungsnummer\n99999999905"), "gls zugestellt Radladen 99999999905".split()),
 (("UPS <pkginfo@ups.com>", "UPS Versandbenachrichtigung, Kontrollnummer 1Z9999999999999999", "Text"), ["ups","unterwegs","","1Z9999999999999999"]),
 (("UPS <pkginfo@ups.com>", "UPS Zustellbenachrichtigung, Kontrollnummer 1Z9999999999999999", "Text"), ["ups","zugestellt","","1Z9999999999999999"]),
 ((A.format("versandbestaetigung"), "Versendet: „Teekanne aus Glas,...“", "Bestellnr. 999-1111111-2222222"), ["amazon","unterwegs","Teekanne aus Glas",None]),
 ((A.format("shipment-tracking"), "In Zustellung: „Teekanne aus Glas,...“", "Bestellnr. 999-1111111-2222222"), ["amazon","heute","Teekanne aus Glas",None]),
 ((A.format("order-update"), "Geliefert: \"Teekanne aus Glas,...“", "Bestellnr. 999-1111111-2222222"), ["amazon","zugestellt","Teekanne aus Glas",None]),
 ((A.format("order-update"), "Artikel erfolgreich storniert: „Teekanne aus Glas,...“", ""), ["amazon","storniert","Teekanne aus Glas",None]),
]
NONE = [
 (D, "Einlieferungsbeleg: Ihr Versand an der Packstation", "Sendungsnummer 123456789012"),
 (H, "Deine Benachrichtigungsfunktion ist aktiviert.", "Sendung zugestellt"),
 (H, "Bitte E-Mail-Adresse bestätigen.", "x"),
 (A.format("promotion5"), "Der Countdown läuft. Geschenke schnell geliefert.", "Angebote"),
 ("Lampenwelt <news@lampenwelt.example>", "Spare 20% auf deine nächste Bestellung", "x"),
 ("Lampenwelt <info@lampenwelt.example>", "Bewerten Sie Ihre Bestellung 123456", "x"),
 ("Lampenwelt <info@lampenwelt.example>", "Ihre Rechnung zur Bestellung 123456", "x"),
 ("Fake <info@dhl.de.boese.example>", "Ihre X Sendung kommt heute", "x"),
 ("Amazon.de <x@amazon-konto.example>", "Bestellbestätigung 4711123", "x"),
 ("Fake <info@nichtdhl.de>", "Ihre X Sendung kommt heute", "x"),
 ("Zeitung <news@example.com>", "Paketmarkt im Wandel, DHL liefert", "zugestellt"),
]
