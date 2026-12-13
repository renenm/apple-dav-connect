"""CardDAV and CalDAV request and parser regressions."""

import asyncio
from datetime import date, datetime
from secrets import token_hex
from zoneinfo import ZoneInfo

import pytest

from custom_components.apple_dav_connect.caldav import parse_events, parse_todos
from custom_components.apple_dav_connect.const import APPLE_CALENDAR, APPLE_CONTACTS
from custom_components.apple_dav_connect.contacts import ContactReader, parse_contact
from custom_components.apple_dav_connect.dav import (
    DavClient,
    DavError,
    https_url,
    multistatus,
)

from .dav_fixture import CONTACTS, EVENTS, TASKS, DavFixture, Response, ics


@pytest.mark.parametrize(
    "value,birthday",
    [
        ("--0229", (2, 29)),
        ("--02-29", (2, 29)),
        ("1604-02-29", (2, 29)),
        ("2020-02-29T00:00:00Z", (2, 29)),
        ("--0230", None),
        ("--1509", None),
        ("unknown", None),
    ],
)
def test_vcard_ignores_an_explicitly_omitted_year(value, birthday):
    card = f"FN:Muster\\, Tü\r\n te\r\nN:Muster;Tüte;;;\r\nitem1.BDAY;X-APPLE-OMIT-YEAR=1604:{value}"
    contact = parse_contact("1", card)
    assert contact.name == "Muster, Tüte"
    assert contact.display_name(True) == "Tüte"
    assert contact.birthday == birthday
    assert contact.birth_year is None
    assert parse_contact("2", "BDAY:--0324") is None


@pytest.mark.parametrize(
    "birthday_line, label",
    [
        ("BDAY:1992-03-24", "Mara Beispiel (34 Jahre)"),
        ("BDAY:19920324T000000Z", "Mara Beispiel (34 Jahre)"),
        ("BDAY:--0324", "Mara Beispiel"),
        ("BDAY:1604-03-24", "Mara Beispiel"),
        ("BDAY;X-APPLE-OMIT-YEAR=1604:1604-03-24", "Mara Beispiel"),
        ("BDAY:2025-02-29", "Mara Beispiel"),
        ("BDAY:2027-03-24", "Mara Beispiel"),
        ("BDAY:2026-03-24", "Mara Beispiel (0 Jahre)"),
        ("BDAY:2025-03-24", "Mara Beispiel (1 Jahr)"),
    ],
)
def test_birthday_label_uses_structured_name_and_valid_age(birthday_line, label):
    contact = parse_contact("1", f"FN:Mara\nN:Beispiel;Mara;;;\n{birthday_line}")
    assert contact.birthday_label(2026, False) == label
    assert contact.birthday_label(2026, True) == "Mara"
    with_display_name = parse_contact(
        "1", f"FN:Mara Beispiel\nN:;Mara;;;\n{birthday_line}"
    )
    assert with_display_name.birthday_label(2026, False) == label


@pytest.mark.parametrize("names", ["FN:Mara\nN:;Mara;;;", "FN:Mara", "N:;Mara;;;"])
def test_birthday_label_if_only_one_name_is_available(names):
    contact = parse_contact("1", f"{names}\nBDAY:1992-03-24")
    assert contact.birthday_label(2026, False) == "Mara (34 Jahre)"
    without_year = parse_contact("2", f"{names}\nBDAY:--0324")
    assert without_year.birthday_label(2026, False) == "Mara"


def test_discovery_incremental_sync_and_removal():
    async def verify():
        fixture = DavFixture()
        card = DavClient(fixture, APPLE_CONTACTS, "test", token_hex(8), "carddav")
        dav = DavClient(fixture, APPLE_CALENDAR, "test", token_hex(8), "caldav")
        books, calendars = await asyncio.gather(card.discover(), dav.discover())
        assert len(books) == 1
        assert books[0].url.endswith(CONTACTS)
        by_kind = {item.components[0]: item.url for item in calendars}
        assert by_kind["VEVENT"].endswith(EVENTS)
        assert by_kind["VTODO"].endswith(TASKS)
        assert all(method in {"PROPFIND", "REPORT"} for method, _, _ in fixture.calls)

        reader = ContactReader(card)
        original = await reader.read(books)
        assert original[0].name == "Alma Beispiel"
        assert await reader.read(books) == original
        assert sum(method == "REPORT" for method, _, _ in fixture.calls) == 1
        fixture.contacts_etag = "v2"
        fixture.bad_card = True
        with pytest.raises(DavError, match="invalid_response"):
            await reader.read(books)
        assert next(iter(reader.cache[books[0].key].values()))[0] == "v1"
        fixture.bad_card = False
        assert await reader.read(books) == original
        fixture.contacts_empty = True
        assert await reader.read(books) == ()

    asyncio.run(verify())


@pytest.mark.parametrize(
    "target",
    [
        "https://contacts.icloud.com.example.invalid/path",
        "https://p12-contacts.icloud.com:8443/path",
        "https://p01-caldav.icloud.com/path",
        "http://contacts.icloud.com/path",
        "https://embedded@contacts.icloud.com/path",
    ],
)
def test_redirect_does_not_forward_account_credentials(target):
    class ForeignRedirect:
        calls = 0

        def request(self, *args, **kwargs):
            self.calls += 1
            return Response(status=302, Location=target)

    fixture = ForeignRedirect()
    client = DavClient(fixture, APPLE_CONTACTS, "test", token_hex(8), "carddav")
    with pytest.raises(DavError):
        asyncio.run(client.discover())
    assert fixture.calls == 1


def test_xml_and_invalid_urls_are_rejected():
    with pytest.raises(DavError, match="invalid_response"):
        multistatus(b'<!DOCTYPE x><d:multistatus xmlns:d="DAV:"/>')
    with pytest.raises(DavError, match="invalid_url"):
        https_url("https://contacts.icloud.com/?identifier=test")
    with pytest.raises(DavError, match="invalid_response"):
        multistatus(
            b'<d:multistatus xmlns:d="DAV:"><d:response><d:href>/event</d:href>'
            b"<d:status>HTTP/1.1 507 Insufficient Storage</d:status>"
            b"</d:response></d:multistatus>"
        )


def test_calendar_expands_recurrence_with_exclusions_moved_dates_and_dst():
    document = ics("""
BEGIN:VEVENT
UID:weekly
DTSTAMP:20261001T120000Z
DTSTART;TZID=Europe/Berlin:20261018T100000
DTEND;TZID=Europe/Berlin:20261018T110000
RRULE:FREQ=WEEKLY;COUNT=4
EXDATE;TZID=Europe/Berlin:20261101T100000
SUMMARY:Regulär
END:VEVENT
BEGIN:VEVENT
UID:weekly
DTSTAMP:20261001T120000Z
RECURRENCE-ID;TZID=Europe/Berlin:20261108T100000
DTSTART;TZID=Europe/Berlin:20261108T150000
DTEND;TZID=Europe/Berlin:20261108T160000
SUMMARY:Verschoben
END:VEVENT
BEGIN:VEVENT
UID:all-day
DTSTAMP:20261001T120000Z
DTSTART;VALUE=DATE:20261025
DTEND;VALUE=DATE:20261026
SUMMARY:Ganztägig
END:VEVENT
BEGIN:VEVENT
UID:cancelled
DTSTAMP:20261001T120000Z
DTSTART;TZID=Europe/Berlin:20261025T080000
DTEND;TZID=Europe/Berlin:20261025T090000
SUMMARY:Abgesagt
STATUS:CANCELLED
END:VEVENT
""")
    zone = ZoneInfo("Europe/Berlin")
    events = parse_events(
        [document],
        datetime(2026, 10, 17, tzinfo=zone),
        datetime(2026, 11, 12, tzinfo=zone),
        zone,
    )
    assert [event.summary for event in events] == [
        "Regulär",
        "Ganztägig",
        "Regulär",
        "Verschoben",
    ]
    assert events[0].start.isoformat() == "2026-10-18T10:00:00+02:00"
    assert events[1].start == date(2026, 10, 25) and events[1].end == date(2026, 10, 26)
    assert events[2].start.isoformat() == "2026-10-25T10:00:00+01:00"
    assert events[3].start.isoformat() == "2026-11-08T15:00:00+01:00"


def test_vtodo_due_dates_and_completion():
    document = ics("""
BEGIN:VTODO
UID:open
DTSTAMP:20261001T120000Z
DUE;VALUE=DATE:20261225
STATUS:NEEDS-ACTION
SUMMARY:Einkauf
END:VTODO
BEGIN:VTODO
UID:done
DTSTAMP:20261001T120000Z
DUE:20261225T090000Z
STATUS:COMPLETED
SUMMARY:Erledigt
END:VTODO
BEGIN:VTODO
UID:cancelled
DTSTAMP:20261001T120000Z
STATUS:CANCELLED
SUMMARY:Entfällt
END:VTODO
""")
    zone = ZoneInfo("Europe/Berlin")
    visible = parse_todos([document], zone, True)
    assert [(item.uid, item.status) for item in visible] == [
        ("open", "needs_action"),
        ("done", "completed"),
    ]
    assert visible[0].due == date(2026, 12, 25)
    assert visible[1].due.isoformat() == "2026-12-25T10:00:00+01:00"
    assert [item.uid for item in parse_todos([document], zone, False)] == ["open"]
