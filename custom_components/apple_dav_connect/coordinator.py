"""Standard HA polling and error handling for independent data sources."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import TypeVar

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .dav import DavError

_LOGGER = logging.getLogger(__name__)
DataT = TypeVar("DataT")


def coordinator_for(
    hass: HomeAssistant,
    entry: ConfigEntry,
    name: str,
    interval: timedelta,
    fetch: Callable[[], Awaitable[DataT]],
    *,
    dav_auth: bool = True,
) -> DataUpdateCoordinator[DataT]:
    """Isolate failures by source and let HA retry or request new credentials."""

    async def update() -> DataT:
        try:
            return await fetch()
        except DavError as err:
            if dav_auth and err.code == "invalid_auth":
                raise ConfigEntryAuthFailed("Apple DAV sign-in rejected") from None
            raise UpdateFailed(f"Apple DAV: {err.code}") from None

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name=name,
        config_entry=entry,
        update_interval=interval,
        update_method=update,
        always_update=False,
    )
    entry.async_create_background_task(
        hass, coordinator.async_request_refresh(), name=name, eager_start=False
    )
    return coordinator


class DavEntity(CoordinatorEntity):
    """Expose unfinished or failed first reads as unavailable."""

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data is not None
