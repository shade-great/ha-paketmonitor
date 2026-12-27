<img src="custom_components/paketmonitor/brand/icon@2x.png" alt="Paketmonitor-Icon" width="120">

# Paketmonitor für Home Assistant

Liest Versand- und Bestellmails aus einem Postfach und zeigt den Status aller Pakete auf einer eigenen Dashboard-Karte. Auf Wunsch kommt bei Änderungen eine Meldung aufs Handy.

![Vorschau mit erfundenen Paketen](docs/vorschau.png)

- **Paketdienste:** DHL, Hermes, DPD, GLS, UPS, FedEx, Amazon
- **Bestellungen:** Amazon und andere Online-Shops, mit Liefertermin, falls genannt
- **Archiv und Verlauf** je Paket
- **Nur lesend:** Am Postfach wird nichts verändert. Alle Daten bleiben in Home Assistant, es gibt keine Abfragen bei Paketdiensten oder anderen Servern.

Der Status ist deshalb so aktuell wie die letzte Mail. Ausgewertet werden vor allem deutsche Mails.

## Voraussetzungen
- Home Assistant 2026.10 oder neuer
- Ein Postfach mit IMAP-Zugang. Empfohlen ist ein eigenes Postfach, an das nur Versandmails weitergeleitet werden. Der Einrichtungsdialog zeigt je Anbieter, welches Passwort nötig ist.
- Outlook.com und Hotmail gehen nicht direkt, weil Microsoft keine Anmeldung mit Passwort mehr erlaubt. Dort hilft eine Weiterleitung an ein anderes Postfach.

## Installation über HACS
1. HACS > Menü (drei Punkte) > Benutzerdefinierte Repositories.
2. `https://github.com/Shade-great/ha-paketmonitor` mit dem Typ „Integration“ hinzufügen.
3. „Paketmonitor“ herunterladen und Home Assistant neu starten.
4. Einstellungen > Geräte & Dienste > Integration hinzufügen > „Paketmonitor“.
5. Mailanbieter wählen, E-Mail-Adresse und Passwort eingeben, danach Meldungen und Paketdienste wählen.
6. Neues Dashboard anlegen und im Raw-Konfigurationseditor den Inhalt von [`beispiele/dashboard.yaml`](beispiele/dashboard.yaml) einfügen.
7. Seite neu laden (PC: Strg+F5).

Ohne HACS: Ordner `custom_components/paketmonitor` nach `/config/custom_components/` kopieren, dann weiter ab dem Neustart.

Einen Button fürs Haupt-Dashboard gibt es in [`beispiele/button.yaml`](beispiele/button.yaml). Er braucht `custom:button-card`.

## Einstellungen („Konfigurieren“)
| Einstellung | Standard |
|---|---|
| Postfach abrufen | alle 10 Minuten |
| Ins Archiv nach | 1 Tag nach der Zustellung |
| Im Archiv aufbewahren | 90 Tage, höchstens 200 Pakete |

## Woher die Angaben kommen
- **Lieferuhrzeit:** Zeitfenster oder Zustellzeit aus der Mail. „ca.“ bedeutet: Zeitpunkt der Zustellmail.
- **Lieferort:** nur, wenn die Mail ihn nennt. Adressen werden nie übernommen.
- **Tage seit Versand:** ab der ersten Versandmail, bei „Bestellt“ ab der Bestellung.
- **Strecke:** zeigt den Status, nicht den Standort.
- Stornierte Pakete wandern sofort ins Archiv, Pakete ohne neue Mail nach 21 Tagen, offene Bestellungen nach 60 Tagen.

## Entitäten
`sensor.paketmonitor_pakete`, `_archiv`, `_bestellt`, `_unterwegs`, `_heute`, `_handeln`, `_zugestellt`, `_letzter_abruf` und `button.paketmonitor_abrufen`.
Aktion `paketmonitor.paket_entfernen` löscht ein Paket (ID steht im Attribut `pakete`).

## Karte in ein anderes Dashboard einbauen
`type: custom:paketmonitor-card`

## Hinweis
Dieses Projekt steht in keiner Verbindung zu den genannten Paketdiensten und Shops. Bitte in Fehlermeldungen keine echten Mails, Adressen oder Sendungsnummern veröffentlichen.

## Entstehung
Entwickelt mit Unterstützung von KI (Claude), getestet und gepflegt von Shade-great.

## Lizenz
[MIT](LICENSE)
