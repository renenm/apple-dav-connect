# Entwicklung und Veröffentlichung

## Projekt und Betrieb

Das Repository enthält eine Integration unter `custom_components/apple_dav_connect/`. `dav.py` ermittelt DAV-Sammlungen und führt lesende HTTPS-Anfragen aus. `contacts.py` hält einen ETag-basierten Kontaktindex im Arbeitsspeicher. `caldav.py` übergibt die iCalendar-Daten an dieselbe Bibliothek wie der lokale Home-Assistant-Kalender. `after_dependencies` im Manifest lässt Home Assistant die dafür passende Bibliotheksversion bereitstellen. `calendar.py`, `todo.py` und `sensor.py` bilden die Daten auf native Entitäten ab. [Home-Assistant-Manifest](https://contributors.home-assistant.io/core/integrations/manifest/#after_dependencies)

Die Integration wählt pro Quelle eigene Aktualisierungen. Ein nicht erreichbarer Kalender blockiert den Kontaktabgleich und die Aufgaben nicht. Eine abgewiesene Anmeldung führt zur HA-Neuanmeldung. Die DAV-Anfragen prüfen TLS und verfolgen nur Weiterleitungen zur gleichen Herkunft oder zwischen den jeweils vorgesehenen Apple-Servern. Standardabfragen verwenden `PROPFIND` und `REPORT`.

## Prüfung

Für die Tests Python 3.14 verwenden. Die Testmatrix enthält die letzte Version mit HACS auf dem 2026.10-Zweig und die Version der Zielinstanz. Tests verwenden synthetische Daten und öffnen keinen Netzwerkport.

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt 'homeassistant==2026.12.2' 'ical==14.3.1'
.venv/bin/python -m pytest -q
```

Für den zweiten Lauf `homeassistant==2026.10.4` und `ical==14.3.0` in einer separaten Umgebung installieren. Geprüft werden unter anderem DAV-Erkennung, TLS-Weiterleitungsregeln, der HA-Einrichtungsdialog und die Neuanmeldung, ETag-Abgleich, Kalenderwiederholungen mit Ausnahmen und Sommerzeit, native Kalender- und Aufgabenaktionen und das Neuladen mit geänderten Optionen. Die Geburtstagstests prüfen das Tagesfenster einschließlich Jahreswechsel, Schaltjahr und Mitternacht sowie beibehaltene Registry-IDs beim Update.

Für `0.2.0` wurden fünf synthetische Kontakte von einem lokalen Radicale-HTTPS-Server eingelesen. In Home Assistant wurden beide Geburtstagssensoren und die Markdown-Karte geprüft. Die Erstversion wurde über denselben Servertyp auch mit einer CalDAV-Terminserie und einer VTODO-Aufgabe geprüft.

Nach dem Push prüft GitHub Actions beide HA-Versionen sowie die Integration mit Hassfest und HACS. Die GitHub-Prüfungen setzen das veröffentlichte Repository voraus.

## Versionierung und Veröffentlichung

1. Die nächste Version als `MAJOR.MINOR.PATCH` festlegen. Korrekturen erhöhen Patch (`0.2.0` → `0.2.1`), abwärtskompatible Funktionen erhöhen Minor und setzen Patch auf null (`0.2.1` → `0.3.0`). Bei inkompatiblen Änderungen erhöhen wir Major und setzen Minor und Patch auf null.
2. Dieselbe Version in `custom_components/apple_dav_connect/manifest.json` und als obersten Versionsabschnitt in [CHANGELOG.md](CHANGELOG.md) eintragen. Tests auf beiden HA-Versionen ausführen und den Commit nach `main` pushen.
3. Nach grünem Branch-Lauf am geprüften Commit einen annotierten Tag `vMAJOR.MINOR.PATCH` anlegen und genau diesen Tag pushen. Die Pipeline prüft Versionsformat und Übereinstimmung von Manifest, Änderungsprotokoll und Tag. Sobald alle Jobs grün sind, veröffentlicht sie die stabile GitHub Release mit dem Abschnitt aus dem Änderungsprotokoll. Die Dateien unter `custom_components/apple_dav_connect/` reichen für die Installation aus.
4. Die veröffentlichte Version im Marketplace oder in HACS auswählen und Home Assistant nach dem Update neu starten. HACS bezieht die Versionsnummer aus der veröffentlichten GitHub Release. Bei einer Änderung des gespeicherten Schemas eine Config-Entry-Migration im Code hinterlegen.

Mit Version 0.1.1 stellt die Migration einen vorhandenen Eintrag einmalig auf den vollständigen Namen mit Alter um. Daraufhin bleibt die Kurzform über **Konfigurieren → Bei Geburtstagen nur Vornamen ohne Alter zeigen** wählbar. Entitätskennung, Zugänge und ausgewählte Datenquellen bleiben beim Update erhalten. Beide HA-Versionen wurden mit einem simulierten bestehenden Eintrag geprüft.

[Semantische Versionierung](https://semver.org/lang/de/) · [HACS-Versionierung](https://www.hacs.xyz/docs/publish/start/#versions) · [HACS-Repositorystruktur](https://www.hacs.xyz/docs/publish/integration/) · [Marketplace-Updates](https://www.home-assistant.io/integrations/marketplace/#keeping-installations-up-to-date)

## Übergabe an das Kiosk-Projekt

Die Tafel kann die HA-Entitäten nach der Installation anhand ihrer Plattform `apple_dav_connect` oder anhand gewählter Entitäts-IDs einbinden. Für Termine und Aufgaben die standardisierten Aktionen `calendar.get_events` und `todo.get_items` verwenden. Für den aktuellen Tag liest die Tafel `date` und `names` aus dem Tagessensor. Das Attribut `days` des Vorschau-Sensors enthält `date` und `names` je Vorschautag. Bei einem bestehenden Setup die tatsächlichen IDs aus der Registry verwenden. Das Konto und sein App-Passwort werden in Home Assistant eingerichtet. Die separat entstandene Vorversion `carddav_birthdays` hat eine eigene Domain und einen eigenen Config Entry. [Sensorformat und Markdown-Karte](../README.md#geburtstage-und-entitäts-ids)
