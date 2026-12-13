"""Read CalDAV events and tasks using the iCalendar library used by HA calendars."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta, tzinfo
from itertools import islice

from homeassistant.components.calendar import CalendarEvent, CalendarEventStatus
from homeassistant.components.todo import TodoItem, TodoItemStatus
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from ical.calendar import Calendar
from ical.calendar_stream import IcsCalendarStream
from ical.event import Event, EventStatus
from ical.exceptions import CalendarError
from ical.todo import TodoStatus

from .dav import CAL, XML_NS, Collection, DavClient, DavError

MAX_ITEMS = 10_000


async def read_events(
    hass: HomeAssistant,
    client: DavClient,
    calendar: Collection,
    start: datetime,
    end: datetime,
    zone: tzinfo,
) -> list[CalendarEvent]:
    """Get server-filtered resources and expand recurrence in the requested interval."""
    if start >= end:
        return []
    date_filter = f'<c:time-range start="{_utc_stamp(start)}" end="{_utc_stamp(end)}"/>'
    documents = await _calendar_query(client, calendar, "VEVENT", date_filter)
    return await hass.async_add_executor_job(parse_events, documents, start, end, zone)


async def read_todos(
    hass: HomeAssistant,
    client: DavClient,
    collection: Collection,
    zone: tzinfo,
    include_completed: bool,
) -> list[TodoItem]:
    """Retrieve a read-only list of VTODO objects."""
    documents = await _calendar_query(client, collection, "VTODO")
    return await hass.async_add_executor_job(
        parse_todos, documents, zone, include_completed
    )


async def _calendar_query(
    client: DavClient,
    collection: Collection,
    component: str,
    filter_xml: str = "",
) -> list[str]:
    body = (
        f"<c:calendar-query {XML_NS}><d:prop><c:calendar-data/></d:prop>"
        '<c:filter><c:comp-filter name="VCALENDAR">'
        f'<c:comp-filter name="{component}">{filter_xml}</c:comp-filter>'
        "</c:comp-filter></c:filter></c:calendar-query>"
    )
    _, rows = await client.request(collection.url, body, depth=1, report=True)
    documents = [props.findtext(CAL + "calendar-data") for _, props in rows]
    if any(not item for item in documents):
        raise DavError("invalid_response")
    return [item for item in documents if item]


def _utc_stamp(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _calendars(documents: list[str]) -> Iterator[Calendar]:
    try:
        for document in documents:
            yield IcsCalendarStream.calendar_from_ics(document)
    except (CalendarError, ValueError, TypeError):
        raise DavError("invalid_response") from None


def local_date(value: date | datetime, zone: tzinfo) -> date | datetime:
    """Preserve all-day dates and assign the HA timezone to floating datetimes."""
    if isinstance(value, datetime):
        return (
            value.replace(tzinfo=zone)
            if value.tzinfo is None
            else value.astimezone(zone)
        )
    return value


def parse_events(
    documents: list[str], start: datetime, end: datetime, zone: tzinfo
) -> list[CalendarEvent]:
    """Keep local dates, VTIMEZONE, RRULE, EXDATE and moved instances."""
    try:
        calendar = Calendar(
            events=[event for part in _calendars(documents) for event in part.events]
        )
        start_local, end_local = start.astimezone(zone), end.astimezone(zone)
        occurrences = calendar.timeline_tz(zone).overlapping(start_local, end_local)
        limited = list(islice(occurrences, MAX_ITEMS + 1))
        if len(limited) > MAX_ITEMS:
            raise DavError("response_too_large")
        return [
            _calendar_event(event, zone)
            for event in limited
            if event.status != EventStatus.CANCELLED
        ]
    except (CalendarError, HomeAssistantError, ValueError, TypeError, OverflowError):
        raise DavError("invalid_response") from None


def _calendar_event(event: Event, zone: tzinfo) -> CalendarEvent:
    start, end = local_date(event.start, zone), local_date(event.end, zone)
    if isinstance(start, datetime) and end == start:
        end = start + timedelta(seconds=1)
    return CalendarEvent(
        start=start,
        end=end,
        summary=event.summary or "CalDAV",
        description=event.description,
        location=event.location,
        uid=event.uid,
        recurrence_id=str(event.recurrence_id)
        if event.recurrence_id is not None
        else None,
        status=CalendarEventStatus(event.status.value.lower())
        if event.status
        else None,
    )


def parse_todos(
    documents: list[str], zone: tzinfo, include_completed: bool
) -> list[TodoItem]:
    """Map the task's due date, completion status and notes to a native item."""
    items = {}
    for part in _calendars(documents):
        for task in part.todos:
            completed = (
                task.status == TodoStatus.COMPLETED or task.completed is not None
            )
            if task.status == TodoStatus.CANCELLED or (
                completed and not include_completed
            ):
                continue
            uid = f"{task.uid}/{task.recurrence_id}" if task.recurrence_id else task.uid
            due = task.due
            if due is None and task.duration:
                due = task.end
            items[uid] = TodoItem(
                uid=uid,
                summary=task.summary or "CalDAV",
                description=task.description,
                status=TodoItemStatus.COMPLETED
                if completed
                else TodoItemStatus.NEEDS_ACTION,
                due=local_date(due, zone) if due is not None else None,
                completed=local_date(task.completed, zone)
                if task.completed is not None
                else None,
            )
            if len(items) > MAX_ITEMS:
                raise DavError("response_too_large")
    return list(items.values())
