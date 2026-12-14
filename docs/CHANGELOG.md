# Änderungsprotokoll

## 0.2.0 · 2026-12-14

- **Apple DAV Geburtstage der nächsten 10 Tage** enthält Geburtstage von morgen bis einschließlich Tag 10. Das Attribut `days` gruppiert Namen und Alter nach ISO-Kalendertag. Beide Sensoren verwenden die Home-Assistant-Zeitzone und aktualisieren sich um Mitternacht.
- Neue Kontaktsensoren und Geburtstagssensoren haben lesbare Standard-IDs. Bereits registrierte IDs und die Attribute des bisherigen Tagessensors bleiben gültig.
- Veröffentlichungen verwenden `MAJOR.MINOR.PATCH`. Nach dem Push eines Versions-Tags veröffentlicht die grüne Pipeline eine stabile GitHub Release mit den passenden Versionshinweisen.
- Der Apple-Hilfelink nutzt einen Platzhalter in beiden Übersetzungen, wie Hassfest es verlangt. Das Konfigurationsschema kennzeichnet die Einrichtung über den Home-Assistant-Dialog.
- GitHub-Beschreibung und Topics ergänzt. Der HACS-Validator führt für dieses benutzerdefinierte Repository alle Prüfungen bis auf die Lizenzanforderung des Standardkatalogs aus.
- Je 33 Tests auf Home Assistant Core 2026.10.4 und 2026.12.2 lokal bestanden. Beide Sensoren und die Markdown-Karte zusätzlich mit synthetischen CardDAV-Kontakten von Radicale über HTTPS geprüft. Der iCloud-Abgleich auf der Zielinstanz folgt nach der Installation.

## 0.1.1 · 2026-12-13

- **Apple DAV Geburtstage heute** hat einen Anzeigenamen und listet die verfügbaren Vor- und Nachnamen mit dem berechneten Alter. Ein fehlender Namensbestandteil oder ein unbekanntes Geburtsjahr wird ausgelassen. Apples Platzhalter für weggelassene Jahre wird erkannt.
- Der bestehende Home-Assistant-Eintrag erhält diese Darstellung beim Update. Die Option für reine Vornamen bleibt wählbar. Die Sensor-ID und die Anzahl als Zustand bleiben erhalten.
- Je 32 Tests auf Home Assistant Core 2026.10.4 und 2026.12.2 mit synthetischen Daten bestanden. Das Marketplace-Update und die Prüfung auf der Zielinstanz stehen aus.

## 0.1.0 · 2026-12-13

- Eigenständige Integration für CardDAV-Kontakte sowie CalDAV-Termine und VTODO-Listen. Kontaktanzahl, Geburtstagssensor, Kontaktsuche für Administratoren sowie native HA-Kalender- und Aufgabenentitäten.
- Ausgewählte native HA-Aufgabenlisten als zusätzliche lesbare Quelle, etwa für über iOS Companion oder die offizielle iCloud-Integration synchronisierte Erinnerungen.
- Einrichtung, Neuanmeldung und Optionsänderungen in Home Assistant. Adressbücher, Kalender, Aufgabenlisten, Namensanzeige und Intervalle konfigurierbar. Stabilität der Entitäts-IDs beim Neuladen geprüft.
- HACS- und Marketplace-Struktur, Manifest, Versionsprüfung, lokale Icons, deutsche und englische Oberfläche sowie GitHub-Prüfungen ergänzt.
- Mit simulierten Daten auf Core 2026.10.4 und 2026.12.2 geprüft. CardDAV und CalDAV zusätzlich über einen lokalen Radicale-HTTPS-Server geprüft. Reale iCloud-Anmeldung und die Installation aus dem GitHub-Repository stehen aus.
