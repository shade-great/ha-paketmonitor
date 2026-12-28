from datetime import datetime, timedelta, UTC
import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType as T
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service
from samples import mail, fwd, D, A, DN
DOM = "paketmonitor"
OPT = {"notify": ["mobile_app_test"], "events": ["heute","abholbereit","problem","zugestellt"], "carriers": ["dhl","amazon"], "interval": 10, "lookback": 14, "archive_after": 1, "archive_days": 90}

async def start(hass, provider="gmail", **u):
    r = await hass.config_entries.flow.async_init(DOM, context={"source": "user"})
    assert r["step_id"] == "user"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"provider": provider})
    assert r["step_id"] == "login" and r["description_placeholders"]["hint"]
    return await hass.config_entries.flow.async_configure(r["flow_id"], u)

async def setup(hass, imap):
    calls = async_mock_service(hass, "notify", "mobile_app_test")
    r = await start(hass, email="test@gmail.com", password="ge he im")
    assert r["type"] is T.FORM and r["step_id"] == "options", r
    r = await hass.config_entries.flow.async_configure(r["flow_id"], OPT)
    assert r["type"] is T.CREATE_ENTRY; await hass.async_block_till_done(wait_background_tasks=True)
    return r["result"], calls

async def refresh(hass, e): await e.runtime_data.async_refresh(); await hass.async_block_till_done(wait_background_tasks=True)

async def test_ablauf(hass, imap):
    now = datetime.now(UTC)
    imap.add(fwd(D, "Ihre LAMPENWELT Sendung ist unterwegs", f"Sendungsnummer: {DN}", now - timedelta(days=1)))
    imap.add(mail("x@example.com", "Hallo", "privat"))
    e, calls = await setup(hass, imap)
    assert e.data["password"] == "geheim" and e.data["server"] == "imap.gmail.com"
    s = hass.states.get("sensor.paketmonitor_pakete"); assert s.state == "1"
    assert s.attributes["pakete"][0]["title"] == "LAMPENWELT"
    assert hass.states.get("sensor.paketmonitor_unterwegs").state == "1"
    assert not calls, "erster Abruf darf nicht melden"
    # private Mail nie ganz geladen, Postfach nur lesend geöffnet
    assert [l for l in imap.log if "FETCH" in l] == ["UID FETCH 1,2 (UID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])", "UID FETCH 1 (BODY.PEEK[]<0.500000>)"]
    assert any(l.startswith("EXAMINE") for l in imap.log) and not any(l.startswith(("SELECT","UID STORE")) for l in imap.log)
    imap.add(fwd(D, "Ihre LAMPENWELT Sendung kommt heute", f"Sendungsnummer {DN}\nzwischen 10:00 und 12:30 Uhr", now))
    await refresh(hass, e)
    assert len(calls) == 1; d = calls[0].data
    assert d["title"] == "DHL: LAMPENWELT kommt heute" and "10:00–12:30" in d["message"] and d["data"]["tag"]
    assert hass.states.get("sensor.paketmonitor_heute").state == "1"
    await refresh(hass, e); assert len(calls) == 1
    # Neustart: nichts doppelt
    await hass.config_entries.async_reload(e.entry_id); await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 1 and hass.states.get("sensor.paketmonitor_pakete").state == "1"
    imap.add(fwd(D, "Ihre LAMPENWELT Sendung liegt am gewünschten Ablageort", f"Sendungsnummer {DN}", now + timedelta(minutes=1)))
    await hass.services.async_call("button", "press", {"entity_id": "button.paketmonitor_abrufen"}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    if len(calls) < 2: await refresh(hass, e)
    assert calls[-1].data["title"] == "DHL: LAMPENWELT zugestellt"
    assert hass.states.get("sensor.paketmonitor_zugestellt").state == "1"
    pid = hass.states.get("sensor.paketmonitor_pakete").attributes["pakete"][0]["id"]
    await hass.services.async_call(DOM, "paket_entfernen", {"id": pid}, blocking=True); await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.paketmonitor_pakete").state == "0"

async def test_amazon_sammelmail(hass, imap):
    now = datetime.now(UTC)
    for i, t in enumerate(("Teekanne", "Lampe", "Buch")):
        imap.add(mail(A.format("versandbestaetigung"), f"Versendet: „{t}...“", f"Nr. 999-1111111-222222{i}", when=now - timedelta(hours=5)))
    e, calls = await setup(hass, imap)
    imap.add(mail(A.format("shipment-tracking"), "In Zustellung: „Teekanne...\" und 1 weitere Artikel", "999-1111111-2222220 999-1111111-2222221", when=now))
    await refresh(hass, e)
    st = {p["title"]: p["status"] for p in hass.states.get("sensor.paketmonitor_pakete").attributes["pakete"]}
    assert st == {"Teekanne": "heute", "Lampe": "heute", "Buch": "unterwegs"}
    assert len(calls) == 2

async def test_fehler_und_server(hass, imap):
    r = await start(hass, email="quatsch", password="x"); assert r["errors"] == {"email": "invalid_email"}
    r = await start(hass, email="a@gmail.com", password="falsch"); assert r["errors"] == {"base": "invalid_auth"}
    r = await start(hass, "andere", email="a@kaputt.example", password="geheim"); assert r["step_id"] == "server"
    c = hass.config_entries.flow.async_configure
    r = await c(r["flow_id"], {"server": "imap.kaputt.example", "port": 993, "folder": "INBOX"}); assert r["errors"] == {"base": "cannot_connect"}
    r = await c(r["flow_id"], {"server": "mail.gut.example", "port": 993, "folder": "Fehlt"}); assert r["errors"] == {"base": "folder_not_found"}
    r = await c(r["flow_id"], {"server": "mail.gut.example", "port": 993, "folder": "INBOX"}); assert r["step_id"] == "options"

async def test_reauth_reconfigure_optionen(hass, imap):
    e, _ = await setup(hass, imap)
    imap.password = "neu"; await refresh(hass, e)
    f = hass.config_entries.flow.async_progress(); assert f[0]["context"]["source"] == "reauth"
    r = await hass.config_entries.flow.async_configure(f[0]["flow_id"], {"password": "neu"})
    assert r["reason"] == "reauth_successful"; await hass.async_block_till_done(wait_background_tasks=True)
    r = await hass.config_entries.flow.async_init(DOM, context={"source": "reconfigure", "entry_id": e.entry_id})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"server": "imap.gmail.com", "port": 993, "folder": "INBOX"})
    assert r["reason"] == "reconfigure_successful" and e.data["password"] == "neu"; await hass.async_block_till_done(wait_background_tasks=True)
    r = await hass.config_entries.options.async_init(e.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {**OPT, "interval": 5})
    assert r["type"] is T.CREATE_ENTRY; await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.update_interval == timedelta(minutes=5)
    assert await hass.config_entries.async_remove(e.entry_id)

async def test_veraltet(hass, imap):
    imap.add(mail(D, "Ihre LAMPENWELT Sendung kommt heute", f"Sendungsnummer {DN}", when=datetime.now(UTC) - timedelta(days=1)))
    imap.add(mail(D, "Ihre ALTBAU Sendung liegt am gewünschten Ablageort", "Sendungsnummer 00340999999999999992", when=datetime.now(UTC) - timedelta(days=5)))
    await setup(hass, imap)
    p = hass.states.get("sensor.paketmonitor_pakete").attributes["pakete"]
    assert [(x["title"], x["status"]) for x in p] == [("LAMPENWELT", "unterwegs")]
    a = hass.states.get("sensor.paketmonitor_archiv"); assert a.state == "1"
    assert a.attributes["pakete"][0]["title"] == "ALTBAU" and a.attributes["pakete"][0]["place"] == "Wunschort"

async def test_verlauf_ort_uhrzeit(hass, imap):
    n = datetime.now(UTC); N = f"Sendungsnummer {DN}"
    imap.add(mail(D, "Ihre LAMPENWELT Sendung ist unterwegs", N, when=n - timedelta(days=3)))
    imap.add(mail(D, "Ihre LAMPENWELT Sendung kommt heute", N + "\nzwischen 10:00 und 12:30 Uhr", when=n - timedelta(hours=3)))
    imap.add(mail(D, "Ihre LAMPENWELT Sendung wurde zugestellt", N + "\n\nIhr Paket wurde um 11:42 Uhr in der Garage abgelegt.", when=n - timedelta(hours=1)))
    e, calls = await setup(hass, imap)
    p = hass.states.get("sensor.paketmonitor_pakete").attributes["pakete"][0]
    assert [x["status"] for x in p["history"]] == ["unterwegs", "heute", "zugestellt"]
    assert (p["place"], p["delivered_time"]) == ("Garage", "11:42")

async def test_storno_ins_archiv(hass, imap):
    n = datetime.now(UTC)
    imap.add(mail(A.format("versandbestaetigung"), "Versendet: „Hülle...“", "999-1111111-2222222", when=n - timedelta(hours=9)))
    imap.add(mail(A.format("order-update"), "Artikel erfolgreich storniert: „Hülle...“", "", when=n))
    await setup(hass, imap)
    assert hass.states.get("sensor.paketmonitor_pakete").state == "0"
    assert hass.states.get("sensor.paketmonitor_archiv").attributes["pakete"][0]["status"] == "storniert"

async def test_update_von_1_0(hass, imap, hass_storage):
    t = datetime.now(UTC).isoformat()
    old = {"id": "dhl-1", "carrier": "dhl", "carrier_name": "DHL", "title": "Alt", "tracking": "1", "orders": [], "status": "unterwegs", "eta": None, "window": None, "url": None, "updated": t}
    e = MockConfigEntry(domain=DOM, title="x", data={"email": "a@gmail.com", "password": "geheim", "server": "s", "port": 993, "folder": "INBOX"}, options={"notify": [], "retention": 2, "interval": 10})
    e.add_to_hass(hass)
    hass_storage[f"{DOM}.{e.entry_id}"] = {"version": 1, "minor_version": 1, "key": "x", "data": {"parcels": {"dhl-1": old}, "uidvalidity": "7", "last_uid": 0}}
    assert await hass.config_entries.async_setup(e.entry_id); await hass.async_block_till_done(wait_background_tasks=True)
    p = hass.states.get("sensor.paketmonitor_pakete").attributes["pakete"][0]
    assert p["title"] == "Alt" and len(p["history"]) == 1
    r = await hass.config_entries.options.async_init(e.entry_id); assert r["type"] is T.FORM

async def test_karte_wird_ausgeliefert(hass, imap, hass_client):
    await setup(hass, imap); c = await hass_client()
    r = await c.get("/paketmonitor/paketmonitor-card.js"); assert r.status == 200 and "customElements" in await r.text()

SH = "Lampenwelt.de Kundenservice <service@lampenwelt.example>"
OPT2 = {**OPT, "carriers": ["dhl", "amazon", "shop"]}
def state(hass, k="pakete"): return hass.states.get("sensor.paketmonitor_" + k)

async def test_bestellung_wird_zum_paket(hass, imap, monkeypatch):
    monkeypatch.setitem(OPT, "carriers", OPT2["carriers"]); n = datetime.now(UTC)
    imap.add(fwd(SH, "Bestellbestätigung LW-123456", "Bestellnummer: LW-123456\nLieferzeit: 2-3 Werktage", n - timedelta(days=2)))
    imap.add(mail(A.format("bestellbestaetigung"), "Bestellt: 2 „Teekanne...“", "999-1111111-2222222", when=n - timedelta(days=1)))
    e, calls = await setup(hass, imap)
    assert state(hass, "bestellt").state == "2" and state(hass, "unterwegs").state == "0"
    imap.add(fwd(D, "Ihre Lampenwelt GmbH Sendung ist unterwegs", f"Sendungsnummer {DN}", n - timedelta(hours=2)))
    imap.add(mail(A.format("versandbestaetigung"), "Versendet: 2 „Teekanne...“", "999-1111111-2222222", when=n - timedelta(hours=1)))
    await refresh(hass, e); p = {x["carrier"]: x for x in state(hass).attributes["pakete"]}
    assert set(p) == {"dhl", "amazon"} and all([h["status"] for h in x["history"]] == ["bestellt", "unterwegs"] for x in p.values())
    assert p["dhl"]["orders"] == ["LW-123456"] and p["dhl"]["eta_end"]
    imap.add(fwd(SH, "Ihre Bestellung LW-123456 wurde versandt", "Bestellnummer: LW-123456", n)); await refresh(hass, e)
    assert state(hass).state == "2" and not calls

async def test_update_von_1_1_liest_bestellungen_nach(hass, imap, hass_storage):
    n = datetime.now(UTC); calls = async_mock_service(hass, "notify", "mobile_app_test")
    imap.add(mail(A.format("bestellbestaetigung"), "Bestellt: „Buch...“", "999-1111111-2222223\nZustellung morgen", when=n - timedelta(days=3)))
    imap.add(mail(A.format("versandbestaetigung"), "Versendet: „Buch...“", "999-1111111-2222223", when=n - timedelta(days=2)))
    imap.add(mail(A.format("bestellbestaetigung"), "Bestellt: „Lampe...“", "999-1111111-2222224", when=n - timedelta(days=1)))
    old = {"id": "amazon-buch-1", "carrier": "amazon", "carrier_name": "Amazon", "title": "Buch", "tracking": None, "orders": ["999-1111111-2222223"], "status": "zugestellt", "eta": None, "window": None, "place": None, "delivered_time": None, "url": None, "updated": n.isoformat(), "history": [{"time": (n - timedelta(days=2)).isoformat(), "status": "unterwegs", "text": "x"}, {"time": n.isoformat(), "status": "zugestellt", "text": "y"}]}
    e = MockConfigEntry(domain=DOM, title="x", minor_version=1, data={"email": "a@gmail.com", "password": "geheim", "server": "s", "port": 993, "folder": "INBOX"}, options={**OPT, "events": ["bestellt", "unterwegs"], "carriers": ["dhl", "amazon"]})
    e.add_to_hass(hass)
    hass_storage[f"{DOM}.{e.entry_id}"] = {"version": 1, "minor_version": 1, "key": "x", "data": {"parcels": {"amazon-buch-1": old}, "archive": {}, "uidvalidity": "7", "last_uid": 3}}
    assert await hass.config_entries.async_setup(e.entry_id); await hass.async_block_till_done(wait_background_tasks=True)
    assert "shop" in e.options["carriers"] and not calls
    p = {x["title"]: x for x in state(hass).attributes["pakete"]}
    assert set(p) == {"Buch", "Lampe"} and p["Buch"]["status"] == "zugestellt" and p["Buch"]["history"][0]["status"] == "bestellt"
    await refresh(hass, e); assert state(hass).state == "2" and not calls

async def test_start_wartet_nicht_auf_postfach(hass, imap):
    import time
    n = datetime.now(UTC); imap.add(fwd(D, "Ihre Lampenwelt Sendung ist unterwegs", f"Sendungsnummer {DN}", n))
    e, calls = await setup(hass, imap); checked = state(hass, "letzter_abruf").state
    imap.delay = 1.5; imap.add(fwd(D, "Ihre Lampenwelt Sendung kommt heute", f"Sendungsnummer {DN}", n + timedelta(minutes=1)))
    a = time.monotonic(); assert await hass.config_entries.async_reload(e.entry_id); assert time.monotonic() - a < 1
    assert e.state is config_entries.ConfigEntryState.LOADED and state(hass).state == "1" and state(hass, "letzter_abruf").state == checked
    assert state(hass).attributes["pakete"][0]["status"] == "unterwegs"
    await hass.async_block_till_done(wait_background_tasks=True)
    assert state(hass).attributes["pakete"][0]["status"] == "heute" and len(calls) == 1

@pytest.mark.parametrize("uid_last", [False, True])
async def test_grosses_postfach_in_etappen(hass, imap, monkeypatch, uid_last):
    monkeypatch.setattr("custom_components.paketmonitor.mailbox.TIME_BUDGET", 0.05); imap.uid_last = uid_last
    n = datetime.now(UTC)
    for i in range(250): imap.add(mail("x@example.com", f"Hallo {i}", "privat"))
    for i in range(6): imap.add(fwd(D, f"Ihre Laden{i} Sendung ist unterwegs", f"Sendungsnummer 0034099999999999990{i}", n - timedelta(hours=9 - i)))
    imap.delay = 0.03; e, calls = await setup(hass, imap)
    assert state(hass).state == "6" and not calls
    assert sum("EXAMINE" in l for l in imap.log) > 2 and sum("HEADER" in l for l in imap.log) < 15
    imap.add(fwd(D, "Ihre Laden0 Sendung kommt heute", "Sendungsnummer 00340999999999999900", n)); await refresh(hass, e); assert len(calls) == 1

async def test_anbieter(hass, imap):
    from custom_components.paketmonitor.providers import PROVIDERS
    f = hass.config_entries.flow
    r = await f.async_init(DOM, context={"source": "user"}); r = await f.async_configure(r["flow_id"], {"provider": "microsoft"})
    assert r["step_id"] == "microsoft"; r = await f.async_configure(r["flow_id"], {}); assert r["step_id"] == "user"
    for key, p in PROVIDERS.items():
        for d in p.domains or ("firma.example",):
            r = await start(hass, key, email=f"{key}@{d}", password="geheim")
            assert r["step_id"] == ("options" if p.server else "server"), (key, d, r)
            if p.server: r = await f.async_configure(r["flow_id"], {**OPT, "notify": []}); assert r["data"]["server"] == p.server and r["data"]["port"] == 993
    for key, mail_, err in (("gmx", "a@web.de", "wrong_provider"), ("gmx", "a@firma.example", "wrong_provider"), ("andere", "a@hotmail.de", "microsoft"), ("gmail", "a@outlook.com", "microsoft")):
        r = await start(hass, key, email=mail_, password="geheim"); assert r["errors"] == {"email": err}, r
    r = await start(hass, "gmail", email="a@firma2.example", password="ge he im"); assert r["step_id"] == "options"
    r = await start(hass, "andere", email="b@web.de", password="geheim"); assert r["step_id"] == "options"
    r = await start(hass, "gmx", email="c@gmx.de", password="ge heim"); assert r["errors"] == {"base": "invalid_auth"}
    r = await start(hass, "gmail", email="gmail@gmail.com", password="geheim"); assert r["reason"] == "already_configured"
    imap.password = "Größe 1"; r = await start(hass, "freenet", email="d@freenet.de", password="Größe 1"); assert r["step_id"] == "options"
    r = await start(hass, "freenet", email="e@freenet.de", password="Größe 2"); assert r["errors"] == {"base": "invalid_auth"}

def P(status="unterwegs", eta=None, eta_end=None, window=None, title="Shop"):
    return {"status": status, "eta": eta, "eta_end": eta_end, "window": window, "title": title}

def test_naechste_lieferung():
    from datetime import date
    from custom_components.paketmonitor.deliveries import calendar_span, delivery_text, upcoming
    t = date(2026, 12, 29)
    f = lambda *p: [(d.isoformat(), x["title"], delivery_text(d, x, t)) for d, x in upcoming(p, t)]
    assert f(P(), P("zugestellt", "2026-12-29"), P("abholbereit", "2026-12-29"), P(eta="2026-12-28")) == []
    assert f(P(eta="2026-12-30", title="B"), P("heute", "2026-12-29", window="10:00–12:30", title="A")) == [("2026-12-29", "A", "Heute: A, 10:00–12:30 Uhr"), ("2026-12-30", "B", "Morgen: B")]
    assert f(P("bestellt", "2026-12-28", "2027-01-02")) == [("2026-12-29", "Shop", "Heute bis Sa. 02.01.: Shop")]
    assert f(P("bestellt", "2026-12-31", title="Z"), P(eta="2026-12-31", title="Y"))[0][1:] == ("Y", "Do. 31.12.: Y")
    a = calendar_span(P("heute", "2026-12-29", window="10:00–12:30"), UTC); assert (a[0].hour, a[1].hour, a[1].minute) == (10, 12, 30)
    assert calendar_span(P("bestellt", "2026-12-28", "2026-12-30", "10:00–12:00"), UTC) == (date(2026, 12, 28), date(2026, 12, 31))
    assert calendar_span(P("heute", "2026-12-29", window="25:00–26:00"), UTC) == (t, date(2026, 12, 30))

async def test_neue_entitaeten(hass, imap):
    from homeassistant.util import dt as dt_util
    n = dt_util.now(); g = lambda i: hass.states.get(i)
    imap.add(fwd(D, "Ihre LAMPENWELT Sendung ist unterwegs", f"Sendungsnummer: {DN}\nZustellung: {n + timedelta(days=1):%d.%m.%Y}", n - timedelta(hours=1)))
    e, calls = await setup(hass, imap); ev = "event.paketmonitor_paketstatus"
    assert g(ev).state == "unknown", "erstes Einlesen ist kein Ereignis"
    s = g("sensor.paketmonitor_naechste_lieferung"); assert s.state == (n + timedelta(days=1)).date().isoformat() and s.attributes["text"] == "Morgen: LAMPENWELT"
    assert g("binary_sensor.paketmonitor_postfach").state == "on" and g("calendar.paketmonitor_lieferungen").attributes["message"] == "DHL: LAMPENWELT"
    r = await hass.services.async_call("calendar", "get_events", {"entity_id": "calendar.paketmonitor_lieferungen", "duration": {"days": 5}}, blocking=True, return_response=True)
    assert [x["summary"] for x in r["calendar.paketmonitor_lieferungen"]["events"]] == ["DHL: LAMPENWELT"]
    imap.add(fwd(D, "Ihre LAMPENWELT Sendung kommt heute", f"Sendungsnummer {DN}\nzwischen 10:00 und 12:30 Uhr", n)); await refresh(hass, e)
    x = g(ev); assert x.attributes["event_type"] == "heute" and x.attributes["title"] == "LAMPENWELT" and x.attributes["window"] == "10:00–12:30"
    assert g("sensor.paketmonitor_naechste_lieferung").attributes["text"] == "Heute: LAMPENWELT, 10:00–12:30 Uhr"
    await refresh(hass, e); assert g(ev).last_updated == x.last_updated
    imap.password = "neu"; await refresh(hass, e)
    assert g("binary_sensor.paketmonitor_postfach").state == "off" and g("sensor.paketmonitor_pakete").state == "unavailable" and g(ev).state == x.state
    imap.password = "geheim"; await refresh(hass, e); assert g("binary_sensor.paketmonitor_postfach").state == "on" and g(ev).last_updated == x.last_updated
    imap.add(fwd(D, "Ihre LAMPENWELT Sendung liegt am gewünschten Ablageort", f"Sendungsnummer {DN}", n + timedelta(minutes=1))); await refresh(hass, e)
    assert g(ev).attributes["event_type"] == "zugestellt" and g("sensor.paketmonitor_naechste_lieferung").state == "unknown" and g("calendar.paketmonitor_lieferungen").state == "off"

@pytest.mark.freeze_time("2026-12-27 12:00:00+00:00")
async def test_liefertag_ohne_neue_mail(hass, imap, freezer):
    await hass.config.async_set_time_zone("Europe/Berlin")
    at = lambda s: freezer.move_to(datetime.fromisoformat(s + "+01:00")); g = lambda i: hass.states.get(i)
    A1 = lambda t, d, n: mail(A.format("versandbestaetigung"), f"Versendet: „{t}...“", f"999-1111111-222222{n}\nZustellung: {d}", when=datetime.fromisoformat("2026-12-27T10:00:00+01:00"))
    imap.add(A1("Controller", "28.12.2026", 1)); imap.add(A1("Buch", "28.12.2026 bis 30.12.2026", 2))
    e, calls = await setup(hass, imap); st = lambda: {x["title"]: (x["status"], x["eta"]) for x in g("sensor.paketmonitor_pakete").attributes["pakete"]}
    assert st()["Controller"] == ("unterwegs", "2026-12-28") and g("sensor.paketmonitor_heute").state == "0"
    at("2026-12-28T00:05:00"); await refresh(hass, e)
    assert st() == {"Controller": ("heute", "2026-12-28"), "Buch": ("unterwegs", "2026-12-28")} and g("sensor.paketmonitor_heute").state == "1" and not calls
    at("2026-12-28T07:05:00"); await refresh(hass, e); await refresh(hass, e)
    assert len(calls) == 1 and "Controller kommt heute" in calls[0].data["title"] and g("event.paketmonitor_paketstatus").attributes["event_type"] == "heute"
    imap.add(mail(A.format("versandbestaetigung"), "Versendet: „Controller...“", "999-1111111-2222221\nZustellung: 28.12.2026", when=datetime.fromisoformat("2026-12-28T08:00:00+01:00")))
    at("2026-12-28T08:05:00"); await refresh(hass, e); assert st()["Controller"][0] == "heute" and len(calls) == 1
    at("2026-12-29T00:05:00"); await refresh(hass, e); assert st()["Controller"] == ("unterwegs", "2026-12-28") and len(calls) == 1
    assert g("sensor.paketmonitor_naechste_lieferung").attributes["title"] == "Buch"
    at("2026-12-30T09:00:00"); await refresh(hass, e); assert st()["Controller"][0] == "unterwegs" and "announce" not in g("sensor.paketmonitor_pakete").attributes["pakete"][0]

@pytest.mark.freeze_time("2026-12-28 09:05:00+00:00")
@pytest.mark.parametrize("parser", [1, 2])
async def test_update_ergaenzt_alte_pakete(hass, imap, hass_storage, parser):
    await hass.config.async_set_time_zone("Europe/Berlin"); calls = async_mock_service(hass, "notify", "mobile_app_test")
    T = lambda s: datetime.fromisoformat(s + "+01:00")
    fw = lambda t, n, day, sent, d: mail("Max <max@example.com>", f"FW: Versendet: „{t}...“", f"From: Amazon.de <versandbestaetigung@amazon.de>\nSent: {sent}\nTo: max@example.com\nSubject: Versendet: „{t}...“\n\nAnkunft {day}\n\nBestellnr. 999-1111111-222222{n}", when=T(d))
    imap.add(fw("Seife", 1, "Montag", "Wednesday, December 23, 2026 12:23:42 AM", "2026-12-26T21:30:00"))
    imap.add(fw("Geloescht", 2, "Montag", "Wednesday, December 23, 2026 12:23:42 AM", "2026-12-26T21:31:00"))
    imap.add(mail(A.format("versandbestaetigung"), "Versendet: „Neu...“", "Ankunft Mittwoch\n999-1111111-2222223", when=T("2026-12-28T10:00:00")))
    x = T("2026-12-26T21:30:00").isoformat()
    old = {"id": "amazon-seife-1", "carrier": "amazon", "carrier_name": "Amazon", "title": "Seife", "tracking": None, "orders": ["999-1111111-2222221"], "status": "unterwegs", "eta": None, "window": None, "place": None, "delivered_time": None, "url": None, "updated": x, "history": [{"time": x, "status": "unterwegs", "text": "Versendet: „Seife...“"}]}
    e = MockConfigEntry(domain=DOM, title="x", minor_version=2, data={"email": "a@gmail.com", "password": "geheim", "server": "s", "port": 993, "folder": "INBOX"}, options={**OPT, "events": ["unterwegs", "heute"]})
    e.add_to_hass(hass)
    hass_storage[f"{DOM}.{e.entry_id}"] = {"version": 1, "minor_version": 1, "key": "x", "data": {"parcels": {"amazon-seife-1": old}, "archive": {}, "uidvalidity": "7", "last_uid": 2, "parser": parser}}
    assert await hass.config_entries.async_setup(e.entry_id); await hass.async_block_till_done(wait_background_tasks=True)
    p = {q["title"]: q for q in state(hass).attributes["pakete"]}; s = p["Seife"]
    assert set(p) == {"Seife", "Neu"}, "gelöschte Pakete kommen nicht zurück, neue Mails gehen nicht verloren"
    assert (s["status"], s["eta"], len(s["history"]), s["history"][0]["time"][:16]) == ("heute", "2026-12-28", 1, "2026-12-23T00:23")
    assert sorted(c.data["title"] for c in calls) == ["Amazon: Neu unterwegs", "Amazon: Seife kommt heute"]
    await refresh(hass, e); assert len(calls) == 2 and state(hass).state == "2"

def iphone(t, n, day, status="Bestellt", sent="22. Dezember 2026 um 17:44:42 MEZ"):
    return mail("Max <max@example.com>", f"Fwd: {status}: 2 „{t}...“", f"Max\n\nAnfang der weitergeleiteten Nachricht:\n\nVon: \"Amazon.de\" <bestellbestaetigung@amazon.de>\nDatum: {sent}\nAn: max@example.com\nBetreff: {status}: 2 „{t}...“\n\nMeine Bestellungen\n\nVielen Dank für deine Bestellung!\n\nBestellt\n\nVersendet\n\nIn Zustellung\n\nZugestellt\n\nAnkunft {day}\n\nMax – Musterstadt\nBestellnr. 999-1111111-222222{n}\n\nBestellung ansehen oder ändern", when=datetime.fromisoformat("2026-12-27T23:50:00+01:00"))

@pytest.mark.freeze_time("2026-12-27 23:00:00+00:00")
async def test_bestellmail_nach_versandmail(hass, imap):
    await hass.config.async_set_time_zone("Europe/Berlin")
    imap.add(mail(A.format("versandbestaetigung"), "Versendet: 2 „Seife Lavendel...“", "Bestellnr. 999-1111111-2222221", when=datetime.fromisoformat("2026-12-23T00:23:00+01:00")))
    e, calls = await setup(hass, imap); assert state(hass).attributes["pakete"][0]["eta"] is None
    imap.add(iphone("Seife Lavendel", 1, "Mittwoch")); imap.add(iphone("Buch", 2, "Dienstag")); await refresh(hass, e)
    p = {q["title"]: q for q in state(hass).attributes["pakete"]}; assert set(p) == {"Seife Lavendel", "Buch"}
    s = p["Seife Lavendel"]; assert (s["status"], s["eta"]) == ("unterwegs", "2026-12-23") and [(h["status"], h["time"][:16]) for h in s["history"]] == [("bestellt", "2026-12-22T17:44"), ("unterwegs", "2026-12-23T00:23")]
    b = p["Buch"]; assert (b["status"], b["eta"], b["updated"][:16]) == ("bestellt", "2026-12-29", "2026-12-22T17:44")

@pytest.mark.freeze_time("2026-12-28 09:10:00+00:00")
async def test_update_mit_versand_und_bestellmail(hass, imap, hass_storage):
    await hass.config.async_set_time_zone("Europe/Berlin"); calls = async_mock_service(hass, "notify", "mobile_app_test")
    x, o = "2026-12-26T21:30:00+01:00", "2026-12-22T17:44:00+01:00"
    imap.add(mail("Max <max@example.com>", "FW: Versendet: 2 „Seife...“", "From: Amazon.de <versandbestaetigung@amazon.de>\nSent: Wednesday, December 23, 2026 12:23:42 AM\nTo: max@example.com\nSubject: Versendet: 2 „Seife...“\n\nAnkunft Montag\nBestellnr. 999-1111111-2222221", when=datetime.fromisoformat(x)))
    imap.add(iphone("Seife", 1, "Dienstag"))
    old = {"id": "amazon-seife-1", "carrier": "amazon", "carrier_name": "Amazon", "title": "Seife", "tracking": None, "orders": ["999-1111111-2222221"], "status": "unterwegs", "eta": None, "eta_end": None, "window": None, "place": None, "delivered_time": None, "url": None, "updated": x, "history": [{"time": o, "status": "bestellt", "text": "Bestellt: 2 „Seife...“"}, {"time": x, "status": "unterwegs", "text": "Versendet: 2 „Seife...“"}]}
    e = MockConfigEntry(domain=DOM, title="x", minor_version=2, data={"email": "a@gmail.com", "password": "geheim", "server": "s", "port": 993, "folder": "INBOX"}, options=OPT); e.add_to_hass(hass)
    hass_storage[f"{DOM}.{e.entry_id}"] = {"version": 1, "minor_version": 1, "key": "x", "data": {"parcels": {"amazon-seife-1": old}, "archive": {}, "uidvalidity": "7", "last_uid": 2, "parser": 2, "quiet": False, "reread": False}}
    assert await hass.config_entries.async_setup(e.entry_id); await hass.async_block_till_done(wait_background_tasks=True)
    (s,) = state(hass).attributes["pakete"]
    assert (s["status"], s["eta"]) == ("heute", "2026-12-28") and [h["time"][:10] for h in s["history"]] == ["2026-12-22", "2026-12-23"]
    assert [c.data["title"] for c in calls] == ["Amazon: Seife kommt heute"]
    assert s["place"] == "Musterstadt"
    imap.add(mail(A.format("order-update"), "Zugestellt: 2 „Seife...“", "Max – Musterstadt\nBestellnr. 999-1111111-2222221\n\nDein Paket wurde im Briefkasten abgelegt.", when=datetime.fromisoformat("2026-12-28T10:09:00+01:00"))); await refresh(hass, e)
    (s,) = state(hass).attributes["pakete"]; assert (s["status"], s["place"]) == ("zugestellt", "Briefkasten")
