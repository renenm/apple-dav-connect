# Apple DAV Connect

Eine eigenständige Home-Assistant-Integration für Kontakte, Geburtstage, Kalendertermine und Aufgaben aus iCloud. Die Integration verbindet CardDAV und CalDAV in einem Einrichtungsdialog und arbeitet mit den nativen Entitäten und Aktionen von Home Assistant.

| Quelle | Anzeige und Zugriff in Home Assistant |
| --- | --- |
| CardDAV-Adressbücher | Kontaktanzahl, Sensor **Apple DAV Geburtstage heute** und Administrator-Aktion `apple_dav_connect.find_contacts` |
| CalDAV-Kalender | Eine `calendar.*`-Entität pro Kalender, für die Kalenderansicht, Kalenderkarten, Aktionen und Automationen |
| CalDAV-Aufgaben | Eine lesbare `todo.*`-Entität pro ausgewählter VTODO-Liste |
| Bereits synchronisierte Apple Reminders | Unter **Vorhandene Home-Assistant-Aufgabenlisten** auswählbar und ebenfalls als lesbare `todo.*`-Entität verfügbar |

Die Integration liest ausschließlich. Ein Kalender- oder Aufgabenabruf ändert keine Daten bei Apple.

## Installation über Marketplace oder HACS

Benötigt Home Assistant **2026.10.4 oder neuer**. Das Projekt ist für ein eigenes GitHub-Repository vorgesehen. In Home Assistant ab 2026.11 übernimmt der Marketplace die Aufgaben von HACS. Für **Aus Link hinzufügen** im Marketplace muss das GitHub-Repository öffentlich und GitHub mit dem Marketplace verbunden sein. Mit HACS lässt sich dieselbe Struktur als **Custom repository** der Kategorie **Integration** verwenden. [Marketplace](https://www.home-assistant.io/integrations/marketplace/#custom-repositories) · [HACS](https://www.hacs.xyz/docs/faq/custom_repositories/)

1. Die GitHub-Adresse unter **Einstellungen → Marketplace → Aus Link hinzufügen** eintragen. Im HACS-Menü heißt der Punkt **Benutzerdefinierte Repositories**. Bei einer Abfrage **Integration** auswählen.
2. **Apple DAV Connect** installieren und einem gegebenenfalls angezeigten Core-Neustart folgen.
3. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** **Apple DAV Connect** öffnen.

GitHub Actions prüft die Integration mit Hassfest, dem HACS-Validator und Tests auf zwei Home-Assistant-Versionen. Beim HACS-Validator ist die Lizenzprüfung für den Standardkatalog ausgenommen, da die Integration als eigenes Repository hinzugefügt wird. [HACS-Prüfregeln](https://www.hacs.xyz/docs/publish/action/#ignorable-checks)

## Einrichtung

1. Im Apple Account ein [App-spezifisches Passwort](https://support.apple.com/de-de/102654) erstellen. Die Apple-Account-E-Mail und dieses Passwort direkt in Home Assistant eintragen. Für iCloud sind `https://contacts.icloud.com/` und `https://caldav.icloud.com/` vorbelegt. Ein leeres Adressfeld deaktiviert diesen Dienst.
2. Adressbücher, Kalender und gegebenenfalls Aufgabenlisten auswählen. Die Optionen enthalten auch das Intervall für Kalender und Aufgaben (Standard 15 Minuten), den Kontaktabgleich (Standard 6 Stunden), die Kurzform für Geburtstage und die Anzeige erledigter Aufgaben.
3. Die Auswahl und Intervalle später über **Konfigurieren** ändern. **Neu konfigurieren** aktualisiert Server, Zugang und die Liste der verfügbaren Quellen. Bei einer abgelehnten Anmeldung bietet Home Assistant eine erneute Authentifizierung an.

Andere HTTPS-DAV-Dienste mit Basic-Authentifizierung lassen sich ebenfalls testen. Der Dialog akzeptiert eine Dienst-URL oder die direkte URL eines Adressbuchs bzw. Kalenders. [CardDAV](https://www.rfc-editor.org/rfc/rfc6352.html) · [CalDAV](https://www.rfc-editor.org/rfc/rfc4791.html)

## Apple Reminders

Apple stellt moderne iCloud-Erinnerungslisten häufig außerhalb von CalDAV bereit. Der DAV-Abruf findet die Aufgabenlisten, die der Server als VTODO-Sammlungen anbietet. Eine fehlende Liste im Einrichtungsdialog ist deshalb kein Hinweis auf eine leere Erinnerungen-App. [Apple zur Umstellung](https://support.apple.com/en-gb/102457) · [CalDAV-Verhalten bei aktualisierten Erinnerungen](https://www.busymac.com/docs/faqs/112990-reminders-in-ios-13-and-macos-catalina-drops-support-for-caldav/)

Sind deine Erinnerungen bereits als `todo.*` in Home Assistant vorhanden, wähle sie unter **Vorhandene Home-Assistant-Aufgabenlisten** aus. Als Quelle kommen Apples iCloud-Integration von Home Assistant oder die Synchronisierung der iOS Companion App infrage. Die Verknüpfung liest die vorhandene Liste über `todo.get_items`. Die native iCloud-Anmeldung läuft in ihrer eigenen Integration. Bei aktiviertem erweitertem Datenschutz kann sie Ende-zu-Ende-verschlüsselte Erinnerungen auslassen. [Apple iCloud in HA](https://www.home-assistant.io/integrations/icloud/#to-do-list) · [iOS Reminders Sync](https://companion.home-assistant.io/docs/integrations/ios-reminders-sync/)

## Schnittstellen

- Termine über die native Kalenderansicht, Kalenderkarten oder `calendar.get_events` abfragen. Die Integration liest den angefragten Zeitraum und expandiert Terminserien. Die Entität hält den aktuellen oder nächsten Termin aus einem 32-Tage-Fenster bereit.
- Aufgaben über die native Aufgabenliste oder `todo.get_items` abfragen. Der Status zählt offene Aufgaben. Fälligkeit, Beschreibung und Abschluss werden übernommen, soweit die Quelle sie liefert.
- **Apple DAV Geburtstage heute** liefert die Anzahl und die Attribute `date` (`YYYY-MM-DD`) und `names` (Liste). Ein Eintrag sieht etwa wie **Mara Beispiel (34 Jahre)** aus. Die Integration verwendet die verfügbaren Vor- und Nachnamen und ergänzt das Alter bei gültigem Geburtsjahr. Bei einem Datum ohne Jahr sowie bei Apples Kennzeichnung für ein weggelassenes Jahr entfällt der Alterszusatz. Um Mitternacht in der Zeitzone von Home Assistant wechselt die Anzeige zum neuen Tag. Der 29. Februar zählt in Schaltjahren am 29. Februar.
- Die Antwort von `apple_dav_connect.find_contacts` enthält `contacts` und `total`. Die Suche erwartet mindestens zwei Zeichen im Feld `name`, optional `limit` (1 bis 50). Sie liefert Anzeigenamen und Geburtstag ohne Jahr. Die Entitäts-IDs stehen nach der Einrichtung unter **Geräte & Dienste → Apple DAV Connect**.

## Daten und Betrieb

Home Assistant speichert die Zugangsdaten in seinen lokalen Config Entries. Das GitHub-Repository enthält ausschließlich Code, Dokumentation und synthetische Tests. Der Kontaktindex bleibt im Arbeitsspeicher. Bei Kontakten fordert der Client nur Namen und Geburtstag an. Manche Server liefern vollständige vCards, aus denen der Client ausschließlich diese Felder übernimmt. Das Geburtsjahr bleibt bei der Berechnung im Arbeitsspeicher. Im Sensor erscheint nur das berechnete Alter. Der Recorder zeichnet die Geburtstagsliste mit Namen und Alter nicht auf. Die ausgewählten Daten sind für HA-Benutzer mit Zugriff auf die jeweiligen Entitäten sichtbar.

Getestet mit Home Assistant Core **2026.10.4** und **2026.12.2** in separaten Testumgebungen sowie mit CardDAV und CalDAV über einen lokalen Radicale-HTTPS-Server. Die Erstversion wurde im Marketplace installiert und las iCloud-Geburtstage auf der Zielinstanz. Die neue Anzeige mit Nachname und Alter wurde mit synthetischen Kontakten geprüft. Der Live-Abgleich dieser Anzeige folgt nach dem Update.

[Entwicklung, Veröffentlichung und Übergabe](docs/ENTWICKLUNG.md) · [Änderungsprotokoll](docs/CHANGELOG.md)
