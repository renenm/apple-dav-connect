"""Native read-only CalDAV tasks and links to already-synced HA to-do lists."""

from datetime import timedelta
from functools import partial

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import AppleDavEntry
from .caldav import read_todos
from .const import (
    CALENDAR_INTERVAL,
    DEFAULT_CALENDAR_MINUTES,
    DOMAIN,
    INCLUDE_COMPLETED,
    NATIVE_TODO,
    TASK_LISTS,
)
from .coordinator import DavEntity, coordinator_for
from .dav import DavError


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AppleDavEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    options = entry.options
    include_completed = options.get(INCLUDE_COMPLETED, False)
    interval = timedelta(
        minutes=options.get(CALENDAR_INTERVAL, DEFAULT_CALENDAR_MINUTES)
    )
    entities = []
    if (client := entry.runtime_data.caldav) is not None:
        for collection in entry.runtime_data.selected(options.get(TASK_LISTS, [])):
            coordinator = coordinator_for(
                hass,
                entry,
                f"Apple DAV tasks {collection.key}",
                interval,
                partial(
                    read_todos,
                    hass,
                    client,
                    collection,
                    dt_util.DEFAULT_TIME_ZONE,
                    include_completed,
                ),
            )
            entities.append(
                DavTodoList(entry, collection.name, collection.key, coordinator)
            )

    registry = er.async_get(hass)
    for source_id in options.get(NATIVE_TODO, []):
        source = registry.async_get(source_id)
        if not source or source.domain != "todo" or source.platform == DOMAIN:
            continue
        name = f"Apple DAV · {source.name or source.original_name or source.entity_id}"
        coordinator = coordinator_for(
            hass,
            entry,
            "Apple DAV linked tasks",
            interval,
            partial(_read_native_list, hass, source_id, include_completed),
            dav_auth=False,
        )
        entities.append(DavTodoList(entry, name, source.id, coordinator))

    async_add_entities(entities)


class DavTodoList(DavEntity, TodoListEntity):
    """Expose HA's standard todo.get_items without Apple write capabilities."""

    def __init__(self, entry: AppleDavEntry, name: str, key: str, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"

    @property
    def todo_items(self) -> list[TodoItem] | None:
        return self.coordinator.data if self.available else None


async def _read_native_list(
    hass: HomeAssistant, source_id: str, include_completed: bool
) -> list[TodoItem]:
    """Reuse the public HA read action, following entity renames by registry ID."""
    source = er.async_get(hass).async_get(source_id)
    if not source or source.domain != "todo" or source.platform == DOMAIN:
        raise DavError("source_unavailable")
    state = hass.states.get(source.entity_id)
    if not state or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        raise DavError("source_unavailable")
    data = {"entity_id": source.entity_id}
    if not include_completed:
        data["status"] = [TodoItemStatus.NEEDS_ACTION]
    try:
        response = await hass.services.async_call(
            "todo", "get_items", data, blocking=True, return_response=True
        )
        items = response[source.entity_id]["items"]
        return [
            TodoItem(
                summary=item.get("summary"),
                uid=item.get("uid"),
                description=item.get("description"),
                due=_parse_date(item["due"]) if item.get("due") else None,
                completed=dt_util.parse_datetime(item["completed"])
                if item.get("completed")
                else None,
                status=TodoItemStatus(item.get("status", TodoItemStatus.NEEDS_ACTION)),
            )
            for item in items
        ]
    except (HomeAssistantError, ValueError, TypeError, KeyError):
        raise DavError("source_unavailable") from None


def _parse_date(value: str):
    return (
        dt_util.parse_datetime(value)
        if "T" in value or " " in value
        else dt_util.parse_date(value)
    )
