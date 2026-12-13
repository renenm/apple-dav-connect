"""Set up an account, choose sources and change the sync settings from HA."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import asdict
from typing import Any

import probatio as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from . import client_for
from .const import (
    ADDRESS_BOOKS,
    APPLE_CALENDAR,
    APPLE_CONTACTS,
    CALDAV_URL,
    CALENDAR_INTERVAL,
    CALENDARS,
    CARDDAV_URL,
    COLLECTIONS,
    CONTACT_INTERVAL,
    DEFAULT_CALENDAR_MINUTES,
    DEFAULT_CONTACT_HOURS,
    DOMAIN,
    FIRST_NAME_ONLY,
    INCLUDE_COMPLETED,
    NATIVE_TODO,
    TASK_LISTS,
)
from .dav import Collection, DavError, Protocol

APPLE_APP_PASSWORD_URL = "https://support.apple.com/102654"


def _collection_options(
    collections: Mapping[str, Collection], current: Mapping[str, Any]
) -> dict:
    by_type = {
        ADDRESS_BOOKS: [
            source for source in collections.values() if source.protocol == "carddav"
        ],
        CALENDARS: [
            source for source in collections.values() if source.accepts("VEVENT")
        ],
        TASK_LISTS: [
            source for source in collections.values() if source.accepts("VTODO")
        ],
    }
    fields = {}
    for field, sources in by_type.items():
        if not sources:
            continue
        choices = [{"value": source.key, "label": source.name} for source in sources]
        default = [
            source.key
            for source in sources
            if field != TASK_LISTS
            or (source.components and "VTODO" in source.components)
        ]
        wanted = current.get(field, default if not current else [])
        allowed = {source.key for source in sources}
        fields[
            vol.Optional(field, default=[key for key in wanted if key in allowed])
        ] = SelectSelector(
            SelectSelectorConfig(
                options=choices, multiple=True, mode=SelectSelectorMode.DROPDOWN
            )
        )
    return fields


def _settings(
    hass: HomeAssistant,
    collections: Mapping[str, Collection],
    current: Mapping[str, Any],
) -> vol.Schema:
    registry = er.async_get(hass)
    blocked = [
        item.entity_id for item in registry.entities.values() if item.platform == DOMAIN
    ]
    linked = [
        entity.entity_id
        for key in current.get(NATIVE_TODO, [])
        if (entity := registry.async_get(key)) is not None
    ]
    return vol.Schema(
        {
            **_collection_options(collections, current),
            vol.Optional(NATIVE_TODO, default=linked): EntitySelector(
                EntitySelectorConfig(
                    filter={"domain": "todo"}, exclude_entities=blocked, multiple=True
                )
            ),
            vol.Required(
                CALENDAR_INTERVAL,
                default=current.get(CALENDAR_INTERVAL, DEFAULT_CALENDAR_MINUTES),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=5,
                    max=120,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement="min",
                )
            ),
            vol.Required(
                CONTACT_INTERVAL,
                default=current.get(CONTACT_INTERVAL, DEFAULT_CONTACT_HOURS),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=1, max=24, mode=NumberSelectorMode.BOX, unit_of_measurement="h"
                )
            ),
            vol.Required(
                FIRST_NAME_ONLY, default=current.get(FIRST_NAME_ONLY, False)
            ): bool,
            vol.Required(
                INCLUDE_COMPLETED, default=current.get(INCLUDE_COMPLETED, False)
            ): bool,
        }
    )


def _normalized_settings(
    hass: HomeAssistant, values: Mapping[str, Any]
) -> dict[str, Any]:
    registry = er.async_get(hass)
    linked = []
    for value in values.get(NATIVE_TODO, []):
        entity = registry.async_get(value)
        if entity is None or entity.domain != "todo" or entity.platform == DOMAIN:
            raise DavError("invalid_todo_source")
        linked.append(entity.id)
    data = dict(values)
    data[NATIVE_TODO] = list(dict.fromkeys(linked))
    if not any(
        data.get(field) for field in (ADDRESS_BOOKS, CALENDARS, TASK_LISTS, NATIVE_TODO)
    ):
        raise DavError("select_source")
    data[CALENDAR_INTERVAL] = int(data[CALENDAR_INTERVAL])
    data[CONTACT_INTERVAL] = int(data[CONTACT_INTERVAL])
    return data


class AppleDavConfigFlow(ConfigFlow, domain=DOMAIN):
    """Use one app-specific password and verify both standard DAV services."""

    VERSION = 1
    MINOR_VERSION = 2
    _entry: ConfigEntry | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowWithReload:
        return AppleDavOptionsFlow()

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        return await self._login("user", user_input)

    async def async_step_reconfigure(self, user_input=None) -> ConfigFlowResult:
        self._entry = self._get_reconfigure_entry()
        return await self._login("reconfigure", user_input)

    async def async_step_reauth(self, entry_data) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None) -> ConfigFlowResult:
        self._entry = self._get_reauth_entry()
        return await self._login("reauth_confirm", user_input)

    async def _login(self, step: str, user_input) -> ConfigFlowResult:
        existing = self._entry.data if self._entry else {}
        values = {**existing, **(user_input or {})}
        errors = {}
        if user_input is not None:
            data = {
                CONF_USERNAME: values[CONF_USERNAME].strip(),
                CONF_PASSWORD: values[CONF_PASSWORD],
                CARDDAV_URL: values.get(CARDDAV_URL, "").strip(),
                CALDAV_URL: values.get(CALDAV_URL, "").strip(),
            }
            errors, collections = await self._discover(data)
            if not errors:
                self._credentials = data
                self._collections = collections
                return await self.async_step_sources()

        fields = {}
        if step != "reauth_confirm":
            fields.update(
                {
                    vol.Required(
                        CONF_USERNAME, default=values.get(CONF_USERNAME, "")
                    ): str,
                    vol.Optional(
                        CARDDAV_URL, default=values.get(CARDDAV_URL, APPLE_CONTACTS)
                    ): str,
                    vol.Optional(
                        CALDAV_URL, default=values.get(CALDAV_URL, APPLE_CALENDAR)
                    ): str,
                }
            )
        fields[vol.Required(vol.Secret(CONF_PASSWORD))] = str
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema(fields),
            errors=errors,
            description_placeholders=(
                {"app_password_url": APPLE_APP_PASSWORD_URL} if step == "user" else None
            ),
        )

    async def _discover(
        self, data: dict[str, Any]
    ) -> tuple[dict[str, str], dict[str, Collection]]:
        async def read(key: str, protocol: Protocol):
            if not data[key]:
                return key, [], None
            try:
                return key, await client_for(self.hass, data, protocol).discover(), None
            except DavError as err:
                return key, [], err.code

        found = await asyncio.gather(
            read(CARDDAV_URL, "carddav"), read(CALDAV_URL, "caldav")
        )
        errors = {}
        collections = {}
        for field, items, error in found:
            if error is not None:
                errors[field] = error
            collections.update({item.key: item for item in items})
        if not errors and not collections:
            errors["base"] = "select_server"
        if self.context.get("source") == "reauth" and errors:
            errors = {"base": next(iter(errors.values()))}
        return errors, collections

    async def async_step_sources(self, user_input=None) -> ConfigFlowResult:
        errors = {}
        current = (
            user_input
            if user_input is not None
            else (self._entry.options if self._entry else {})
        )
        if user_input is not None:
            try:
                options = _normalized_settings(self.hass, user_input)
            except DavError as err:
                errors["base"] = err.code
            else:
                data = {
                    **self._credentials,
                    COLLECTIONS: {
                        key: asdict(value) for key, value in self._collections.items()
                    },
                }
                if self._entry:
                    return self.async_update_reload_and_abort(
                        self._entry, data=data, options=options
                    )
                return self.async_create_entry(
                    title="Apple DAV Connect", data=data, options=options
                )
        return self.async_show_form(
            step_id="sources",
            data_schema=_settings(self.hass, self._collections, current),
            errors=errors,
        )


class AppleDavOptionsFlow(OptionsFlowWithReload):
    """Change selections and intervals using cached collection descriptions."""

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            try:
                options = _normalized_settings(self.hass, user_input)
            except DavError as err:
                errors["base"] = err.code
            else:
                return self.async_create_entry(data=options)
        collections = {
            key: Collection(**item)
            for key, item in self.config_entry.data[COLLECTIONS].items()
        }
        options = self.config_entry.options if user_input is None else user_input
        return self.async_show_form(
            step_id="init",
            data_schema=_settings(self.hass, collections, options),
            errors=errors,
        )
