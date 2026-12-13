"""Native HA calendar entities for the selected CalDAV collections."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import AppleDavEntry
from .caldav import read_events
from .const import CALENDAR_INTERVAL, CALENDARS, DEFAULT_CALENDAR_MINUTES
from .coordinator import DavEntity, coordinator_for
from .dav import Collection, DavError

LOOKAHEAD = timedelta(days=32)


@dataclass(frozen=True)
class EventWindow:
    start: datetime
    end: datetime
    events: list[CalendarEvent]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AppleDavEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.caldav is not None:
        async_add_entities(
            [
                DavCalendar(hass, entry, collection)
                for collection in entry.runtime_data.selected(
                    entry.options.get(CALENDARS, [])
                )
            ]
        )


class DavCalendar(DavEntity, CalendarEntity):
    """Use HA's standard Calendar view, service calls and event triggers."""

    _unrecorded_attributes = frozenset({"message", "location"})

    def __init__(
        self, hass: HomeAssistant, entry: AppleDavEntry, collection: Collection
    ) -> None:
        self._client = entry.runtime_data.caldav
        self._collection = collection
        self._attr_name = collection.name
        self._attr_unique_id = f"{entry.entry_id}_{collection.key}"
        if collection.color:
            self._attr_initial_color = collection.color
        coordinator = coordinator_for(
            hass,
            entry,
            f"Apple DAV calendar {collection.key}",
            timedelta(
                minutes=entry.options.get(CALENDAR_INTERVAL, DEFAULT_CALENDAR_MINUTES)
            ),
            self._read_window,
        )
        super().__init__(coordinator)

    async def _read_window(self) -> EventWindow:
        now = dt_util.now()
        start = (now - timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        end = start + LOOKAHEAD
        events = await self._read(start, end)
        return EventWindow(start, end, events)

    async def _read(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        return await read_events(
            self.coordinator.hass,
            self._client,
            self._collection,
            start,
            end,
            dt_util.DEFAULT_TIME_ZONE,
        )

    @property
    def event(self) -> CalendarEvent | None:
        if not self.available:
            return None
        now = dt_util.now()
        return next(
            (
                event
                for event in self.coordinator.data.events
                if event.end_datetime_local > now
            ),
            None,
        )

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Answer through HA's native calendar.get_events and calendar dashboard."""
        if start_date >= end_date:
            return []
        window = self.coordinator.data
        if self.available and window.start <= start_date <= end_date <= window.end:
            return [
                event
                for event in window.events
                if event.end_datetime_local > start_date
                and event.start_datetime_local < end_date
            ]
        try:
            return await self._read(start_date, end_date)
        except DavError as err:
            raise HomeAssistantError(f"Apple DAV: {err.code}") from None
