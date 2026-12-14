"""Native aggregate sensors for the selected CardDAV address books."""

from abc import abstractmethod
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from . import AppleDavEntry
from .const import FIRST_NAME_ONLY
from .coordinator import DavEntity

BIRTHDAY_LOOKAHEAD_DAYS = 10


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AppleDavEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.contacts is not None:
        async_add_entities(
            [ContactCount(entry), BirthdaysToday(entry), BirthdaysUpcoming(entry)]
        )


class ContactCount(DavEntity, SensorEntity):
    """Show the count without putting the contact index in HA state attributes."""

    _attr_has_entity_name = True
    _attr_translation_key = "contacts"
    _attr_icon = "mdi:contacts-outline"

    def __init__(self, entry: AppleDavEntry) -> None:
        super().__init__(entry.runtime_data.contacts)
        self._attr_unique_id = f"{entry.entry_id}_contacts"
        self.entity_id = "sensor.apple_dav_contacts"

    @property
    def native_value(self) -> int | None:
        if self.coordinator.data is None:
            return None
        return len(self.coordinator.data)


class BirthdaySensor(DavEntity, SensorEntity):
    """Refresh birthday data on contact updates and at local midnight."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:cake-variant-outline"

    def __init__(self, entry: AppleDavEntry) -> None:
        super().__init__(entry.runtime_data.contacts)
        self._attr_unique_id = f"{entry.entry_id}_{self._attr_translation_key}"
        self.entity_id = f"sensor.apple_dav_{self._attr_translation_key}"
        self._first_name = entry.options.get(FIRST_NAME_ONLY, False)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._compute(dt_util.now())
        self.async_on_remove(
            async_track_time_change(
                self.hass, self._midnight, hour=0, minute=0, second=0
            )
        )

    @callback
    def _midnight(self, now: datetime) -> None:
        self._compute(now)
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._midnight(dt_util.now())

    def _compute(self, now: datetime) -> None:
        if not self.available:
            self._attr_native_value = None
            self._attr_extra_state_attributes = None
            return
        self._attr_native_value, self._attr_extra_state_attributes = (
            self._birthday_state(now.date())
        )

    def _birthday_names(self, days: list[date]) -> dict[date, list[str]]:
        dates_by_birthday = {(day.month, day.day): day for day in days}
        names = {day: [] for day in days}
        for contact in self.coordinator.data:
            if (day := dates_by_birthday.get(contact.birthday)) is not None:
                names[day].append(contact.birthday_label(day.year, self._first_name))
        for labels in names.values():
            labels.sort(key=str.casefold)
        return names

    @abstractmethod
    def _birthday_state(self, today: date) -> tuple[int, dict[str, Any]]:
        """Return the count and attributes for the local calendar date."""


class BirthdaysToday(BirthdaySensor):
    """Expose today's birthday names."""

    _attr_translation_key = "birthdays_today"
    _unrecorded_attributes = frozenset({"names"})

    def _birthday_state(self, today: date) -> tuple[int, dict[str, Any]]:
        names = self._birthday_names([today])[today]
        return len(names), {"date": today.isoformat(), "names": names}


class BirthdaysUpcoming(BirthdaySensor):
    """Expose birthdays grouped by date for the next ten local calendar days."""

    _attr_translation_key = "birthdays_upcoming"
    _unrecorded_attributes = frozenset({"days"})

    def _birthday_state(self, today: date) -> tuple[int, dict[str, Any]]:
        days = [
            today + timedelta(days=offset)
            for offset in range(1, BIRTHDAY_LOOKAHEAD_DAYS + 1)
        ]
        names_by_day = self._birthday_names(days)
        return sum(len(names) for names in names_by_day.values()), {
            "start_date": days[0].isoformat(),
            "end_date": days[-1].isoformat(),
            "days": [
                {"date": day.isoformat(), "names": names}
                for day, names in names_by_day.items()
                if names
            ],
        }
