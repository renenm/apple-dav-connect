"""Native aggregate sensors for the selected CardDAV address books."""

from datetime import datetime

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from . import AppleDavEntry
from .const import FIRST_NAME_ONLY
from .coordinator import DavEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AppleDavEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.contacts is not None:
        async_add_entities([ContactCount(entry), BirthdaysToday(entry)])


class ContactCount(DavEntity, SensorEntity):
    """Show the count without putting the contact index in HA state attributes."""

    _attr_translation_key = "contacts"
    _attr_icon = "mdi:contacts-outline"

    def __init__(self, entry: AppleDavEntry) -> None:
        super().__init__(entry.runtime_data.contacts)
        self._attr_unique_id = f"{entry.entry_id}_contacts"

    @property
    def native_value(self) -> int | None:
        if self.coordinator.data is None:
            return None
        return len(self.coordinator.data)


class BirthdaysToday(DavEntity, SensorEntity):
    """Expose today's birthday names and roll the date over locally at midnight."""

    _attr_has_entity_name = True
    _attr_translation_key = "birthdays_today"
    _attr_icon = "mdi:cake-variant-outline"
    _unrecorded_attributes = frozenset({"names"})

    def __init__(self, entry: AppleDavEntry) -> None:
        super().__init__(entry.runtime_data.contacts)
        self._attr_unique_id = f"{entry.entry_id}_birthdays_today"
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
        names = sorted(
            (
                contact.birthday_label(now.year, self._first_name)
                for contact in self.coordinator.data
                if contact.birthday == (now.month, now.day)
            ),
            key=str.casefold,
        )
        self._attr_native_value = len(names)
        self._attr_extra_state_attributes = {
            "date": now.date().isoformat(),
            "names": names,
        }
