"""Apple DAV Connect config entry and read-only contact lookup."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from functools import partial
from typing import Any

import probatio as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    ADDRESS_BOOKS,
    CALDAV_URL,
    CARDDAV_URL,
    COLLECTIONS,
    CONTACT_INTERVAL,
    DEFAULT_CONTACT_HOURS,
    DOMAIN,
    FIRST_NAME_ONLY,
)
from .contacts import Contact, ContactReader
from .coordinator import coordinator_for
from .dav import Collection, DavClient, Protocol

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = (Platform.CALENDAR, Platform.SENSOR, Platform.TODO)


@dataclass
class Runtime:
    collections: dict[str, Collection]
    caldav: DavClient | None
    contacts: DataUpdateCoordinator[tuple[Contact, ...]] | None

    def selected(self, keys: list[str]) -> list[Collection]:
        return [self.collections[key] for key in keys if key in self.collections]


type AppleDavEntry = ConfigEntry[Runtime]


def client_for(
    hass: HomeAssistant, data: dict[str, Any], protocol: Protocol
) -> DavClient:
    url_key = CARDDAV_URL if protocol == "carddav" else CALDAV_URL
    return DavClient(
        async_get_clientsession(hass),
        data[url_key],
        data[CONF_USERNAME],
        data[CONF_PASSWORD],
        protocol,
    )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the optional native action used to read contacts by name."""

    async def find_contacts(call: ServiceCall) -> ServiceResponse:
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.state is not ConfigEntryState.LOADED:
                continue
            coordinator = entry.runtime_data.contacts
            if (
                coordinator is None
                or coordinator.data is None
                or not coordinator.last_update_success
            ):
                continue
            query = call.data["name"].casefold()
            limit = call.data["limit"]
            matching = sorted(
                (
                    contact
                    for contact in coordinator.data
                    if query in contact.name.casefold()
                ),
                key=lambda contact: contact.name.casefold(),
            )
            return {
                "contacts": [
                    {
                        "name": contact.name,
                        "birthday": (
                            f"--{contact.birthday[0]:02d}-{contact.birthday[1]:02d}"
                            if contact.birthday
                            else None
                        ),
                    }
                    for contact in matching[:limit]
                ],
                "total": len(matching),
            }
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="contacts_unavailable"
        )

    async_register_admin_service(
        hass,
        DOMAIN,
        "find_contacts",
        find_contacts,
        schema=vol.Schema(
            {
                vol.Required("name"): vol.All(
                    str, str.strip, vol.Length(min=2, max=200)
                ),
                vol.Optional("limit", default=15): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=50)
                ),
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: AppleDavEntry) -> bool:
    """Apply the birthday display default to existing installations once."""
    if entry.version != 1:
        return False
    if entry.minor_version < 2:
        hass.config_entries.async_update_entry(
            entry,
            options={**entry.options, FIRST_NAME_ONLY: False},
            minor_version=2,
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AppleDavEntry) -> bool:
    data = dict(entry.data)
    collections = {key: Collection(**item) for key, item in data[COLLECTIONS].items()}
    address_books = [
        collections[key]
        for key in entry.options.get(ADDRESS_BOOKS, ())
        if key in collections
    ]
    runtime = Runtime(
        collections=collections,
        caldav=client_for(hass, data, "caldav") if data[CALDAV_URL] else None,
        contacts=None,
    )
    if address_books:
        reader = ContactReader(client_for(hass, data, "carddav"))
        runtime.contacts = coordinator_for(
            hass,
            entry,
            "Apple DAV contacts",
            timedelta(hours=entry.options.get(CONTACT_INTERVAL, DEFAULT_CONTACT_HOURS)),
            partial(reader.read, address_books),
        )
    entry.runtime_data = runtime
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AppleDavEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
