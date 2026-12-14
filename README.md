# Apple DAV Connect

Eine eigenständige Home-Assistant-Integration für Kontakte, Geburtstage, Kalendertermine und Aufgaben aus iCloud. Die Integration verbindet CardDAV und CalDAV in einem Einrichtungsdialog und arbeitet mit den nativen Entitäten und Aktionen von Home Assistant.

| Quelle | Anzeige und Zugriff in Home Assistant |
| --- | --- |
| CardDAV-Adressbücher | Kontaktanzahl, Geburtstage für heute und die nächsten 10 Tage sowie Administrator-Aktion `apple_dav_connect.find_contacts` |
| CalDAV-Kalender | Eine `calendar.*`-Entität pro Kalender, für die Kalenderansicht, Kalenderkarten, Aktionen und Automationen |
| CalDAV-Aufgaben | Eine lesbare `todo.*`-Entität pro ausgewählter VTODO-Liste |
| Bereits synchronisierte Apple Reminders | Unter **Vorhandene Home-Assistant-Aufgabenlisten** auswählbar und ebenfalls als lesbare `todo.*`-Entität verfügbar |

Die Integration liest ausschließlich. Ein Kalender- oder Aufgabenabruf ändert keine Daten bei Apple.

## Installation über Marketplace oder HACS

Benötigt Home Assistant **2026.10.4 oder neuer**. Das Projekt ist für ein eigenes GitHub-Repository vorgesehen. In Home Assistant ab 2026.11 übernimmt der Marketplace die Aufgaben von HACS. Für **Aus Link hinzufügen** im Marketplace muss das GitHub-Repository öffentlich und GitHub mit dem Marketplace verbunden sein. Mit HACS lässt sich dieselbe Struktur als **Custom repository** der Kategorie **Integration** verwenden. [Marketplace](https://www.home-assistant.io/integrations/marketplace/#custom-repositories) · [HACS](https://www.hacs.xyz/docs/faq/custom_repositories/)

1. Die GitHub-Adresse unter **Einstellungen → Marketplace → Aus Link hinzufügen** eintragen. Im HACS-Menü heißt der Punkt **Benutzerdefinierte Repositories**. Bei einer Abfrage **Integration** auswählen.
2. **Apple DAV Connect** installieren und einem gegebenenfalls angezeigten Core-Neustart folgen.
3. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** **Apple DAV Connect** öffnen.

Für Updates im Marketplace oder in HACS die stabile Version aus den GitHub Releases verwenden. Ab `v0.2.0` erscheinen die Veröffentlichungen nach bestandener GitHub-Pipeline. [GitHub Releases](https://github.com/renenm/apple-dav-connect/releases)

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
- Die Antwort von `apple_dav_connect.find_contacts` enthält `contacts` und `total`. Die Suche erwartet mindestens zwei Zeichen im Feld `name`, optional `limit` (1 bis 50). Sie liefert Anzeigenamen und Geburtstag ohne Jahr.

### Geburtstage und Entitäts-IDs

| Standard-Entitäts-ID | Zustand | Attribute |
| --- | --- | --- |
| `sensor.apple_dav_contacts` | Anzahl der Kontakte | |
| `sensor.apple_dav_birthdays_today` | Anzahl der Geburtstage heute | `date` und `names` |
| `sensor.apple_dav_birthdays_upcoming` | Anzahl der Geburtstage von morgen bis einschließlich Tag 10 | `start_date`, `end_date` und `days` |

Alle Datumsfelder sind Kalendertage in der Home-Assistant-Zeitzone im Format `YYYY-MM-DD`. `start_date` und `end_date` sind beide inklusive. Das Attribut `days` enthält für jedes Datum mit Geburtstagen einen Eintrag mit `date` und `names`, chronologisch sortiert. Innerhalb eines Tages sind die Namen alphabetisch sortiert. Sind im Fenster keine Geburtstage, ist der Zustand `0` und `days` ist `[]`. Bis zum ersten erfolgreichen Kontaktabgleich und bei einem Abruffehler sind die Sensoren `unavailable`. Beide Geburtstagssensoren wechseln um Mitternacht in der Home-Assistant-Zeitzone auf das neue Tagesfenster.

```json
{
  "start_date": "2026-12-15",
  "end_date": "2026-12-24",
  "days": [
    {"date": "2026-12-15", "names": ["Mara Beispiel (34 Jahre)", "Toni Beispiel"]},
    {"date": "2026-12-20", "names": ["Noa Beispiel"]}
  ]
}
```

In beiden Sensoren verwendet die Integration die verfügbaren Vor- und Nachnamen und ergänzt bei bekanntem Geburtsjahr das Alter am jeweiligen Geburtstag. Die Einstellung **Bei Geburtstagen nur Vornamen ohne Alter zeigen** gilt für beide. Der 29. Februar erscheint in Schaltjahren am 29. Februar.

Die tatsächlichen Entitäts-IDs stehen unter **Einstellungen → Geräte & Dienste → Apple DAV Connect**. Bereits registrierte IDs, auch die früheren IDs mit der langen Kennung, bleiben beim Update gültig. Du kannst sie in den Entitätseinstellungen bei Bedarf selbst ändern und die Verweise in Dashboards, Vorlagen und Automationen entsprechend umstellen. Bei einer belegten Standard-ID vergibt Home Assistant einen Suffix. [Entitäten anpassen](https://www.home-assistant.io/docs/configuration/customizing-entities/#changing-the-attributes-of-an-entity)

### Beispiel für eine Markdown-Karte

```yaml
type: markdown
content: |
  {% set today = 'sensor.apple_dav_birthdays_today' %}
  {% set upcoming = 'sensor.apple_dav_birthdays_upcoming' %}
  {% if has_value(today) %}
  ### Heute
  {% for name in state_attr(today, 'names') or [] %}
  - {{ name }}
  {% else %}
  Keine Geburtstage heute.
  {% endfor %}
  {% else %}
  Die Geburtstage für heute sind gerade nicht verfügbar.
  {% endif %}

  {% if has_value(upcoming) %}
  {% for day in state_attr(upcoming, 'days') or [] %}
  ### {{ strptime(day.date, '%Y-%m-%d').strftime('%d.%m.%Y') }}
  {% for name in day.names %}
  - {{ name }}
  {% endfor %}
  {% else %}
  Keine Geburtstage in den nächsten 10 Tagen.
  {% endfor %}
  {% else %}
  Die Vorschau ist gerade nicht verfügbar.
  {% endif %}
```

## Daten und Betrieb

Home Assistant speichert die Zugangsdaten in seinen lokalen Config Entries. Das GitHub-Repository enthält ausschließlich Code, Dokumentation und synthetische Tests. Der Kontaktindex bleibt im Arbeitsspeicher. Bei Kontakten fordert der Client nur Namen und Geburtstag an. Manche Server liefern vollständige vCards, aus denen der Client ausschließlich diese Felder übernimmt. In den Sensoren erscheint das berechnete Alter. Der Recorder schließt die Attribute `names` und `days` mit Namen und Alter von der Aufzeichnung aus. Die ausgewählten Daten sind für HA-Benutzer mit Zugriff auf die jeweiligen Entitäten sichtbar.

Für `0.2.0` bestanden je 33 Tests mit Home Assistant Core **2026.10.4** und **2026.12.2**. Die beiden Geburtstagssensoren wurden zusätzlich mit synthetischen Kontakten von einem lokalen Radicale-HTTPS-Server geprüft. Das Markdown-Beispiel wurde mit diesen Sensordaten in Home Assistant gerendert. Die Erstversion wurde im Marketplace installiert und las iCloud-Geburtstage auf der Zielinstanz. Die Prüfung von `0.2.0` mit iCloud folgt nach der Installation des Updates.

[Entwicklung, Veröffentlichung und Übergabe](docs/ENTWICKLUNG.md) · [Änderungsprotokoll](docs/CHANGELOG.md)
