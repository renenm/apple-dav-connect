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

Für den zweiten Lauf `homeassistant==2026.10.4` und `ical==14.3.0` in einer separaten Umgebung installieren. Geprüft werden unter anderem DAV-Erkennung, TLS-Weiterleitungsregeln, der HA-Einrichtungsdialog und die Neuanmeldung, ETag-Abgleich, Kalenderwiederholungen mit Ausnahmen und Sommerzeit, native Kalender- und Aufgabenaktionen und das Neuladen mit geänderten Optionen. Ein zusätzlicher lokaler HTTPS-Lauf mit Radicale prüfte einen CardDAV-Kontakt, drei Instanzen einer CalDAV-Terminserie und eine VTODO-Aufgabe.

Nach dem Push prüft GitHub Actions beide HA-Versionen sowie die Integration mit Hassfest und HACS. Die GitHub-Prüfungen setzen das veröffentlichte Repository voraus.

## Erstes Release und spätere Updates

1. Ein leeres öffentliches Repository **apple-dav-connect** anlegen. Die Adresse `renenm/apple-dav-connect` ist in Manifest und Beispielen vorgesehen. Bei einem anderen GitHub-Konto die Manifest-Links entsprechend ändern. GitHub-Beschreibung etwa **Apple CardDAV and CalDAV integration for Home Assistant** und Topics `home-assistant`, `hacs`, `carddav`, `caldav`.
2. Mit `git push -u origin main --follow-tags` den Branch und den lokalen annotierten Tag `v0.1.0` pushen. Anschließend auf GitHub eine **Release** zum gepushten Tag veröffentlichen. HACS verwendet die Release-Version für den Updatestand. Die Dateien unter `custom_components/apple_dav_connect/` reichen für die Installation aus.
3. Für die nächste Veröffentlichung `version` in `manifest.json` und das [Änderungsprotokoll](CHANGELOG.md) aktualisieren, Tests ausführen und einen passenden neuen Tag und eine GitHub Release erstellen.
4. Eine neue Version im Marketplace oder in HACS installieren und einen bei Bedarf angebotenen Core-Neustart durchführen. `apple_dav_connect` und die stabilen Entitätskennungen erhalten die vorhandene Einrichtung. Bei einer Änderung des gespeicherten Schemas eine Config-Entry-Migration im Code hinterlegen.

Mit Version 0.1.1 stellt die Migration einen vorhandenen Eintrag einmalig auf den vollständigen Namen mit Alter um. Daraufhin bleibt die Kurzform über **Konfigurieren → Bei Geburtstagen nur Vornamen ohne Alter zeigen** wählbar. Entitätskennung, Zugänge und ausgewählte Datenquellen bleiben beim Update erhalten. Beide HA-Versionen wurden mit einem simulierten bestehenden Eintrag geprüft.

[HACS-Versionierung](https://www.hacs.xyz/docs/publish/start/#versions) · [HACS-Repositorystruktur](https://www.hacs.xyz/docs/publish/integration/) · [Marketplace-Updates](https://www.home-assistant.io/integrations/marketplace/#updating-repositories)

## Übergabe an das Kiosk-Projekt

Die Tafel kann die HA-Entitäten nach der Installation anhand ihrer Plattform `apple_dav_connect` oder anhand gewählter Entitäts-IDs einbinden. Für Termine und Aufgaben die standardisierten Aktionen `calendar.get_events` und `todo.get_items` verwenden. Für die Geburtstage liefert der Sensor `date` und `names`. Die Entitäten nach dem ersten Abgleich mit dem Benutzerkonto aus der Registry lesen, da sich die IDs nach Namen und bereits vergebenen IDs richten. Das Konto und sein App-Passwort werden in Home Assistant eingerichtet. Die separat entstandene Vorversion `carddav_birthdays` hat eine eigene Domain und einen eigenen Config Entry.
