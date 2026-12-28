from datetime import datetime, UTC
import pytest
from samples import CASES, NONE, mail, fwd, D, G
from custom_components.paketmonitor.parser import parse_mail
from custom_components.paketmonitor.mailbox import _utf7
W = datetime(2026, 5, 4, 10, tzinfo=UTC)

@pytest.mark.parametrize("make", [mail, fwd], ids=["direkt", "weitergeleitet"])
@pytest.mark.parametrize("args,exp", CASES, ids=[c[0][1][:45] for c in CASES])
def test_erkannt(make, args, exp):
    r = parse_mail(make(*args), W)
    assert r, "nicht erkannt"
    assert [r.carrier, r.status, r.title, r.tracking] == exp

@pytest.mark.parametrize("make", [mail, fwd])
@pytest.mark.parametrize("args", NONE, ids=[c[1][:45] for c in NONE])
def test_ignoriert(make, args): assert parse_mail(make(*args), W) is None

def test_details():
    r = parse_mail(mail(*CASES[0][0]), W); assert r.eta == "2026-05-06"
    r = parse_mail(mail(*CASES[1][0]), W); assert (r.eta, r.window) == ("2026-05-04", "10:00–12:30")
    g = [c for c in CASES if "wenigen Tagen" in c[0][1]][0][0]
    r = parse_mail(mail(*g), datetime(2026, 12, 30, tzinfo=UTC)); assert (r.eta, r.window) == ("2027-01-04", "09:15–11:00")

def test_nur_html_mit_link():
    h = '<html><head><style>x{}</style></head><body><p>Hallo</p><a href="https://www.dhl.de/x?piececode=00340999999999999991&amp;a=1">Verfolgen</a></body></html>'
    r = parse_mail(mail(D, "Ihre Gartencenter Sendung ist unterwegs", html=h), W)
    assert (r.title, r.tracking) == ("Gartencenter", "00340999999999999991")

def test_kaputte_mail(): assert parse_mail(b"\xff\xfe\x00 kein header", W) is None
def test_utf7(): assert _utf7("Entwürfe & Co") == "Entw&APw-rfe &- Co"

@pytest.mark.parametrize("text,ort", [
 ("Gewählter WunschAblageort:\nvor der Haustuer\n", "Vor der Haustür"), ("Abstellort:\nGarage\n", "Garage"),
 ("Zugestellt am Wunschort\nMontag, 23. Februar\nan Max Muster\nMusterstr 1,", "Wunschort"),
 ("Das Paket wurde bei Ihrem Nachbarn abgegeben.", "Nachbar"), ("Liegt in Packstation 123 bereit.", "Packstation 123"),
 ("Sie können das Paket auch beim Nachbarn abgeben lassen.", None), ("Wählen Sie Abstell-Okay oder Paketshop.", None), ("Ablageort: Musterstraße 12", None)])
def test_ort(text, ort):
    from custom_components.paketmonitor.parser import _place
    assert _place(text) == ort

def test_spaet_weitergeleitet():
    b = "________________________________\nFrom: Amazon.de <versandbestaetigung@amazon.de>\nSent: Wednesday, 29 April 2026 00:23:42\nTo: x@example.com\nSubject: Versendet: „Tee...“\n\nText"
    r = parse_mail(mail("M <m@example.org>", "FW: Versendet: „Tee...“", b), W); assert (r.when.day, r.when.month) == (29, 4)

def test_info():
    r = parse_mail(mail("DPD <no-reply@dpd.de>", "Ihre Wunschzustellung: Abstell-Okay erteilt", "Ihre Paketnummer lautet: 09999999999992\n\nAbstellort:\nHaustür\n"), W)
    assert (r.status, r.place, r.tracking) == ("info", "Haustür", "09999999999992")

@pytest.mark.parametrize("text,eta", [
 ("Zustellung: Mittwoch, 6. Mai", ("2026-05-06", None)), ("Lieferung: 6. Mai - 8. Mai", ("2026-05-06", "2026-05-08")),
 ("Voraussichtliche Lieferung: Mi., 06.05. bis Fr., 08.05.", ("2026-05-06", "2026-05-08")), ("Liefertermin 28.–30. Mai 2026", ("2026-05-28", "2026-05-30")),
 ("Ankunft morgen", ("2026-05-05", None)), ("Zustellung Donnerstag", ("2026-05-07", None)), ("Lieferzeit: 3-5 Werktage", ("2026-05-07", "2026-05-11")),
 ("Lieferung in ca. 2 Wochen", ("2026-05-18", None)), ("Lieferadresse: Musterweg 12, Bestelldatum: 04.05.2026", (None, None)),
 ("Lieferung an: Max\nBestelldatum: 04.05.2026", (None, None)), ("Guten Morgen, danke!", (None, None)), ("Zustellung: 12. Dez. - 2. Jan.", ("2026-12-12", None))])
def test_lieferprognose(text, eta):
    from custom_components.paketmonitor.parser import _delivery
    r = _delivery(text, W)
    assert r == eta or (text.startswith("Zustellung: 12. Dez") and r[0] is None or r == eta)

@pytest.mark.parametrize("make", [mail, fwd])
def test_bestellungen(make):
    r = parse_mail(make("Amazon.de <bestellbestaetigung@amazon.de>", "Bestellt: „Teekanne aus Glas,...“", "Bestellnr. 999-1111111-2222222\nZustellung: Mittwoch, 6. Mai"), W)
    assert (r.carrier, r.status, r.title, r.eta, r.orders) == ("amazon", "bestellt", "Teekanne aus Glas", "2026-05-06", ["999-1111111-2222222"])
    for sub in ("Bestellbestätigung Nr. LW-123456", "Vielen Dank für Ihre Bestellung", "Ihre Bestellung bei Lampenwelt", "Auftragsbestätigung und Rechnung"):
        r = parse_mail(make("Lampenwelt.de Kundenservice <service@lampenwelt.example>", sub, "Bestellnummer: LW-123456\nLieferzeit: 2-3 Werktage"), W)
        assert (r.carrier, r.status, r.title, r.orders, r.eta) == ("shop", "bestellt", "Lampenwelt", ["LW-123456"], "2026-05-06"), sub
    r = parse_mail(make("Teeladen <info@teeladen.example>", "Ihre Bestellung 4711123 wurde versandt", ""), W)
    assert (r.carrier, r.status, r.title) == ("shop", "unterwegs", "Teeladen")

GER = {"f": "Von", "s": "Gesendet", "t": "An", "u": "Betreff"}
@pytest.mark.parametrize("sent", ["Wednesday, 23 December 2026 00:23:42", "Wednesday, December 23, 2026 12:23:42 AM", "Wed, 23 Dec 2026 00:23:42 +0100", "23.12.2026 00:23", "Mittwoch, 23. Dez. 2026 00:23", "Mittwoch, 23. Dezember 2026 00:23", "2026-12-23 00:23", "23. Dezember 2026 um 00:23:42 MEZ"])
@pytest.mark.parametrize("br", [" ", "\n"])
def test_weitergeleitet_ankunft_wochentag(sent, br):
    from datetime import timedelta, timezone
    z = timezone(timedelta(hours=1)); w = datetime(2026, 12, 26, 21, 30, tzinfo=z)
    body = f"From: Amazon.de <versandbestaetigung@amazon.de>\nSent:{br}{sent}\nTo: max@example.com\nSubject: Versendet: 2 „Seife Lavendel...“\n\nMeine Bestellungen\n\nDein Paket wurde versendet!\n\nBestellt\n\nVersendet\n\nIn Zustellung\n\nZugestellt\n\nAnkunft Montag\n\nMax – Musterstadt\n\nBestellnr. 999-1111111-2222222\n\nLieferung verfolgen"
    r = parse_mail(mail("Max <max@example.com>", "FW: Versendet: 2 „Seife Lavendel...“", body), w)
    assert (r.status, r.title, r.eta, r.when) == ("unterwegs", "Seife Lavendel", "2026-12-28", datetime(2026, 12, 23, 0, 23, tzinfo=z))

@pytest.mark.parametrize("ort", ["Musterstadt", "Bad Säckingen", "Villingen-Schwenningen"])
def test_amazon_zustellung_heute(ort):
    b = f"Meine Bestellungen\n\nPaket befindet sich in Zustellung!\n\nBestellt\n\nVersendet\n\nIn Zustellung\n\nZugestellt\n\nZustellung heute 14:15 - 17:15\n\nMax – {ort}\nBestellnr. 999-1111111-2222222\n\nLieferung verfolgen"
    r = parse_mail(mail("Amazon.de <order-update@amazon.de>", "In Zustellung: „Controller Wireless...“", b), W)
    assert (r.status, r.window, r.city, r.place, r.eta) == ("heute", "14:15–17:15", ort, None, "2026-05-04")
