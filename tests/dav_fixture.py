"""Synthetic DAV responses. This server has no credentials or real user data."""

from __future__ import annotations

from datetime import datetime, timedelta
from html import escape

from homeassistant.util import dt as dt_util
from yarl import URL

from custom_components.apple_dav_connect.dav import XML_NS

CARD_SHARD = "https://p12-contacts.icloud.com"
CAL_SHARD = "https://p12-caldav.icloud.com"
CONTACTS = "/account/contacts/main/"
EVENTS = "/account/calendars/family/"
TASKS = "/account/calendars/tasks/"


def multistatus(*rows: str) -> str:
    return f"<d:multistatus {XML_NS}>{''.join(rows)}</d:multistatus>"


def resource(path: str, props: str) -> str:
    return (
        f"<d:response><d:href>{escape(path)}</d:href><d:propstat>"
        f"<d:prop>{props}</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat>"
        "<d:propstat><d:prop><d:getcontenttype/></d:prop>"
        "<d:status>HTTP/1.1 404 Not Found</d:status></d:propstat></d:response>"
    )


def ics(content: str) -> str:
    return f"BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//Synthetic DAV//EN\n{content.strip()}\nEND:VCALENDAR"


class Response:
    """The subset of aiohttp's response used by DavClient."""

    def __init__(self, body: str = "", status: int = 207, **headers: str) -> None:
        self.body = body.encode()
        self.status = status
        self.headers = headers
        self.content = self

    async def iter_chunked(self, size: int):
        for start in range(0, len(self.body), size):
            yield self.body[start : start + size]

    async def __aenter__(self) -> Response:
        return self

    async def __aexit__(self, *args) -> None:
        return None


class DavFixture:
    """Run standard discovery, mixed collections and report requests from both clients."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.no_tasks = False
        self.deny = False
        self.contacts_empty = False
        self.contact_birth_year = None
        self.contacts_etag = "v1"
        self.bad_card = False
        self.calendar_failure = False
        self.now: datetime = dt_util.utcnow()

    def request(self, method, url: URL, *, headers, data, allow_redirects, timeout):
        assert url.scheme == "https"
        assert not allow_redirects
        assert headers["Authorization"].startswith("Basic ")
        assert method in {"PROPFIND", "REPORT"}
        path = url.path
        body = data.decode()
        self.calls.append((method, path, body))
        if self.deny:
            return Response(status=401)
        if path == "/":
            shard = CARD_SHARD if url.host == "contacts.icloud.com" else CAL_SHARD
            return Response(status=301, Location=f"{shard}/principal/")
        if path == "/principal/":
            kind = "a:addressbook" if url.origin() == URL(CARD_SHARD) else "c:calendar"
            return Response(
                multistatus(
                    resource(
                        path,
                        f"<{kind}-home-set><d:href>/home/</d:href></{kind}-home-set>",
                    )
                )
            )
        if path == "/home/" and url.origin() == URL(CARD_SHARD):
            return Response(
                multistatus(
                    resource(
                        CONTACTS,
                        "<d:resourcetype><a:addressbook/></d:resourcetype>"
                        "<d:displayname>Test-Adressbuch</d:displayname>",
                    )
                )
            )
        if path == "/home/":
            props = "<d:resourcetype><c:calendar/></d:resourcetype><d:displayname>{name}</d:displayname>"
            kinds = '<c:supported-calendar-component-set><c:comp name="{kind}"/></c:supported-calendar-component-set>'
            rows = [
                resource(
                    EVENTS,
                    props.format(name="Testkalender") + kinds.format(kind="VEVENT"),
                )
            ]
            if not self.no_tasks:
                rows.append(
                    resource(
                        TASKS,
                        props.format(name="Testaufgaben") + kinds.format(kind="VTODO"),
                    )
                )
            return Response(multistatus(*rows))
        if path == CONTACTS:
            assert url.origin() == URL(CARD_SHARD)
            return self.contact_response(method, headers, body)
        assert method == "REPORT" and url.origin() == URL(CAL_SHARD)
        if path == EVENTS:
            if self.calendar_failure:
                return Response(status=503)
            assert '<c:comp-filter name="VEVENT">' in body
            assert "<c:time-range start=" in body
            (starts, ends) = [
                (self.now + timedelta(minutes=delta)).strftime("%Y%m%dT%H%M%SZ")
                for delta in (30, 60)
            ]
            document = ics(
                f"""
                BEGIN:VEVENT
                UID:example-event
                DTSTAMP:20261001T120000Z
                DTSTART:{starts}
                DTEND:{ends}
                SUMMARY:Testtermin
                LOCATION:Testort
                END:VEVENT
            """.replace(" " * 16, "")
            )
        else:
            assert path == TASKS and '<c:comp-filter name="VTODO">' in body
            document = ics(
                """
                BEGIN:VTODO
                UID:example-task
                DTSTAMP:20261001T120000Z
                DUE;VALUE=DATE:20261225
                STATUS:NEEDS-ACTION
                SUMMARY:Testaufgabe
                END:VTODO
                BEGIN:VTODO
                UID:completed-task
                DTSTAMP:20261001T120000Z
                COMPLETED:20261002T120000Z
                STATUS:COMPLETED
                SUMMARY:Erledigte Aufgabe
                END:VTODO
            """.replace(" " * 16, "")
            )
        return Response(
            multistatus(
                resource(
                    path + "object.ics",
                    f"<c:calendar-data>{escape(document)}</c:calendar-data>",
                )
            )
        )

    def contact_response(self, method, headers, body):
        card_path = CONTACTS + "synthetic-1.vcf"
        if method == "PROPFIND":
            rows = [
                resource(CONTACTS, "<d:resourcetype><a:addressbook/></d:resourcetype>")
            ]
            if headers["Depth"] == "1" and not self.contacts_empty:
                rows.append(
                    resource(card_path, f"<d:getetag>{self.contacts_etag}</d:getetag>")
                )
            return Response(multistatus(*rows))
        assert '<a:prop name="BDAY"/>' in body and card_path in body
        if self.bad_card:
            return Response(multistatus())
        birthday = dt_util.as_local(self.now).strftime("--%m%d")
        if self.contact_birth_year is not None:
            birthday = dt_util.as_local(self.now).strftime(
                f"{self.contact_birth_year:04d}-%m-%d"
            )
        card = f"""BEGIN:VCARD
VERSION:3.0
FN:Alma Beispiel
N:Beispiel;Alma;;;
BDAY:{birthday}
EMAIL:alma@example.invalid
END:VCARD"""
        return Response(
            multistatus(
                resource(card_path, f"<a:address-data>{escape(card)}</a:address-data>")
            )
        )
