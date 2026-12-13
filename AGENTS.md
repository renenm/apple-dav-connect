# Arbeitsregeln für Apple DAV Connect

- Dieses Repository ist eine eigenständige Home-Assistant-Integration. Die Laufzeitdateien liegen vollständig unter `custom_components/apple_dav_connect/`. Das Kiosk-Projekt und die von Hand installierte Vorversion werden unabhängig gepflegt.
- Vor Änderungen README und [Entwicklung und Veröffentlichung](docs/ENTWICKLUNG.md) lesen. Relevante Änderungen mit Prüfung und offenen Punkten auch in README oder Fachdateien und im [Änderungsprotokoll](docs/CHANGELOG.md) dokumentieren.
- Apple-Zugänge werden vom Benutzer in Home Assistant eingegeben. Ausschließlich synthetische Kontakte, Kalender, Aufgaben und Anmeldedaten in Tests verwenden. Weder Zugangsdaten noch DAV-Rohantworten, echte Personendaten, HA-Sicherungen oder Konfigurationsspeicher versionieren oder ausgeben.
- DAV bleibt lesend. Bei neuen Quellen native HA-Entitäten, Aktionen und Config Entries bevorzugen. Abfragen von HA-Aufgabenlisten verwenden die öffentliche Aktion `todo.get_items`.
- Stabile Entitäts-IDs und gespeicherte Einstellungen bei Updates erhalten. Bei einem inkompatiblen Config-Entry-Schema die Version erhöhen und eine HA-Migration testen. Bei einer Veröffentlichung Manifest-Version, Git-Tag und Änderungsprotokoll abgleichen.
- Zielsystem nach diesem Entwicklungsauftrag in HACS oder Marketplace durch den Benutzer installieren. Lokale Implementierung, simulierte HA-Prüfung, interoperabler Testserver und echte iCloud-Installation separat benennen.
