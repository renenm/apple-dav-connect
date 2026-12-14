"""Exercise the actual HA integration flow and native domain services."""

import asyncio
import secrets
from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from homeassistant import auth, bootstrap, config_entries, core, loader
from homeassistant.helpers import entity_platform, entity_registry, translation
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.apple_dav_connect.config_flow import AppleDavConfigFlow
from custom_components.apple_dav_connect.const import (
    ADDRESS_BOOKS,
    APPLE_CALENDAR,
    APPLE_CONTACTS,
    CALDAV_URL,
    CALENDAR_INTERVAL,
    CALENDARS,
    CARDDAV_URL,
    COLLECTIONS,
    CONTACT_INTERVAL,
    DOMAIN,
    FIRST_NAME_ONLY,
    INCLUDE_COMPLETED,
    NATIVE_TODO,
    TASK_LISTS,
)
from custom_components.apple_dav_connect.contacts import Contact
from custom_components.apple_dav_connect.dav import Collection
from custom_components.apple_dav_connect.sensor import BirthdaysToday

from .dav_fixture import DavFixture


async def make_hass(tmp_path):
    hass = core.HomeAssistant(str(tmp_path))
    hass.config.skip_pip = True
    loader.async_setup(hass)
    hass.config_entries = config_entries.ConfigEntries(hass, {})
    assert await bootstrap.async_load_base_functionality(hass)
    hass.auth = await auth.auth_manager_from_config(hass, [], [])
    # Exercise HA's real platforms and services in-process without opening a listening port.
    with patch("homeassistant.components.http.server.HomeAssistantHTTP.async_bind"):
        assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "websocket_api", {})
    return hass


def test_flow_native_calendar_contacts_todos_and_update(tmp_path):
    async def verify():
        hass = await make_hass(tmp_path)
        fixture = DavFixture()
        try:
            with patch(
                "custom_components.apple_dav_connect.async_get_clientsession",
                return_value=fixture,
            ):
                await verify_flow(hass, fixture)
        finally:
            await hass.async_stop(force=True)

    asyncio.run(verify())


async def verify_flow(hass, fixture):
    registry = entity_registry.async_get(hass)
    manager = hass.config_entries
    assert DOMAIN in await loader.async_get_config_flows(hass)
    labels = await translation.async_get_translations(hass, "de", "config", [DOMAIN])
    assert (
        labels[f"component.{DOMAIN}.config.step.user.data.password"]
        == "App-spezifisches Passwort"
    )

    todo_form = await manager.flow.async_init("local_todo", context={"source": "user"})
    await manager.flow.async_configure(
        todo_form["flow_id"], {"todo_list_name": "Companion demo"}
    )
    await hass.async_block_till_done()
    source = next(
        item for item in registry.entities.values() if item.platform == "local_todo"
    )
    await hass.services.async_call(
        "todo",
        "add_item",
        {
            "entity_id": source.entity_id,
            "item": "Von Companion",
            "due_date": "2026-12-27",
        },
        blocking=True,
    )

    form = await manager.flow.async_init(DOMAIN, context={"source": "user"})
    description_key = f"component.{DOMAIN}.config.step.user.description"
    english = await translation.async_get_translations(hass, "en", "config", [DOMAIN])
    for translations in (labels, english):
        description = translations[description_key]
        assert "({app_password_url})" in description
        assert "](https://support.apple.com/102654)" in description.format(
            **form["description_placeholders"]
        )
    creds = {
        "username": "fake@example.invalid",
        "password": secrets.token_hex(8),
        CARDDAV_URL: APPLE_CONTACTS,
        CALDAV_URL: APPLE_CALENDAR,
    }
    fixture.deny = True
    error = await manager.flow.async_configure(form["flow_id"], creds)
    assert error["errors"] == {CARDDAV_URL: "invalid_auth", CALDAV_URL: "invalid_auth"}
    assert creds["password"] not in str(error)
    fixture.deny = False

    form = await manager.flow.async_configure(form["flow_id"], creds)
    assert form["step_id"] == "sources"
    choices = form["data_schema"]({})
    assert (
        len(choices[ADDRESS_BOOKS])
        == len(choices[CALENDARS])
        == len(choices[TASK_LISTS])
        == 1
    )
    choices[NATIVE_TODO] = [source.entity_id]
    created = await manager.flow.async_configure(form["flow_id"], choices)
    entry = created["result"]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert entry.options[NATIVE_TODO] == [source.id]

    def entity_id(domain, key):
        return registry.async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}")

    birth_id = entity_id("sensor", "birthdays_today")
    contact_id = entity_id("sensor", "contacts")
    upcoming_id = entity_id("sensor", "birthdays_upcoming")
    assert birth_id == "sensor.apple_dav_birthdays_today"
    assert contact_id == "sensor.apple_dav_contacts"
    assert upcoming_id == "sensor.apple_dav_birthdays_upcoming"
    birthday = hass.states.get(birth_id)
    assert birthday.state == "1"
    assert birthday.attributes["names"] == ["Alma Beispiel"]
    assert birthday.attributes["friendly_name"] == "Apple DAV birthdays today"
    assert birthday.attributes["date"] == dt_util.now().date().isoformat()
    assert "names" in birthday.state_info["unrecorded_attributes"]
    contacts = hass.states.get(contact_id)
    assert contacts.state == "1"
    assert contacts.attributes["friendly_name"] == "Apple DAV contacts"
    upcoming = hass.states.get(upcoming_id)
    assert upcoming.state == "0"
    assert upcoming.attributes["days"] == []
    assert (
        upcoming.attributes["friendly_name"] == "Apple DAV birthdays in the next 10 days"
    )
    assert "days" in upcoming.state_info["unrecorded_attributes"]
    response = await hass.services.async_call(
        DOMAIN, "find_contacts", {"name": "alma"}, blocking=True, return_response=True
    )
    assert response == {
        "contacts": [
            {"name": "Alma Beispiel", "birthday": dt_util.now().strftime("--%m-%d")}
        ],
        "total": 1,
    }

    calendar_id = entity_id("calendar", choices[CALENDARS][0])
    todo_id = entity_id("todo", choices[TASK_LISTS][0])
    native_id = entity_id("todo", source.id)
    assert calendar_id and todo_id and native_id
    event_items = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": calendar_id,
            "start_date_time": dt_util.now().isoformat(),
            "duration": {"hours": 3},
        },
        return_response=True,
        blocking=True,
    )
    assert event_items[calendar_id]["events"][0]["summary"] == "Testtermin"

    for target, expected in ((todo_id, "Testaufgabe"), (native_id, "Von Companion")):
        tasks = await hass.services.async_call(
            "todo",
            "get_items",
            {"entity_id": target},
            return_response=True,
            blocking=True,
        )
        assert [item["summary"] for item in tasks[target]["items"]] == [expected]
        assert hass.states.get(target).attributes.get("supported_features", 0) == 0

    # A provider error affects the calendar without clearing contacts or tasks.
    fixture.calendar_failure = True
    platform = next(
        p
        for p in entity_platform.async_get_platforms(hass, DOMAIN)
        if p.domain == "calendar"
    )
    await platform.entities[calendar_id].coordinator.async_refresh()
    assert hass.states.get(calendar_id).state == "unavailable"
    assert hass.states.get(contact_id).state == "1"
    assert hass.states.get(todo_id).state == "1"
    fixture.calendar_failure = False

    options = await manager.options.async_init(entry.entry_id)
    values = options["data_schema"]({})
    values[FIRST_NAME_ONLY] = True
    values[INCLUDE_COMPLETED] = True
    values[CALENDAR_INTERVAL] = 7
    values[CONTACT_INTERVAL] = 3
    await manager.options.async_configure(options["flow_id"], values)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entity_id("calendar", choices[CALENDARS][0]) == calendar_id
    assert hass.states.get(birth_id).attributes["names"] == ["Alma"]
    assert entry.runtime_data.contacts.update_interval == timedelta(hours=3)
    tomorrow = dt_util.now().date() + timedelta(days=1)
    upcoming_contact = Contact(
        "2", "Mara Beispiel", "Mara", (tomorrow.month, tomorrow.day), birth_year=2000
    )
    entry.runtime_data.contacts.async_set_updated_data((upcoming_contact,))
    assert hass.states.get(upcoming_id).attributes["days"] == [
        {"date": tomorrow.isoformat(), "names": ["Mara"]},
    ]

    tasks = await hass.services.async_call(
        "todo", "get_items", {"entity_id": todo_id}, return_response=True, blocking=True
    )
    assert len(tasks[todo_id]["items"]) == 2

    auth = await manager.flow.async_init(
        DOMAIN,
        context={"source": "reauth", "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert auth["step_id"] == "reauth_confirm"
    assert creds["password"] not in str(auth)
    new = await manager.flow.async_configure(
        auth["flow_id"], {"password": secrets.token_hex(8)}
    )
    renewed = await manager.flow.async_configure(new["flow_id"], new["data_schema"]({}))
    assert renewed["reason"] == "reauth_successful"
    await hass.async_block_till_done(wait_background_tasks=True)

    sensors = next(
        p
        for p in entity_platform.async_get_platforms(hass, DOMAIN)
        if p.domain == "sensor"
    )
    sensors.entities[birth_id]._midnight(dt_util.now() + timedelta(days=1))
    assert hass.states.get(birth_id).state == "0"
    assert hass.states.get(birth_id).attributes["names"] == []

    fixture.contacts_etag = "v2"
    fixture.bad_card = True
    await entry.runtime_data.contacts.async_refresh()
    assert hass.states.get(upcoming_id).state == "unavailable"
    assert "days" not in hass.states.get(upcoming_id).attributes
    fixture.bad_card = False
    await entry.runtime_data.contacts.async_refresh()
    assert hass.states.get(upcoming_id).state == "0"
    assert hass.states.get(upcoming_id).attributes["days"] == []
    assert await manager.async_unload(entry.entry_id)


async def setup_carddav_entry(hass, **options):
    manager = hass.config_entries
    form = await manager.flow.async_init(DOMAIN, context={"source": "user"})
    form = await manager.flow.async_configure(
        form["flow_id"],
        {
            "username": "fake@example.invalid",
            "password": secrets.token_hex(8),
            CARDDAV_URL: APPLE_CONTACTS,
            CALDAV_URL: "",
        },
    )
    values = form["data_schema"]({}) | options
    created = await manager.flow.async_configure(form["flow_id"], values)
    await hass.async_block_till_done(wait_background_tasks=True)
    return created["result"]


def test_upcoming_birthdays_use_local_dates_across_year_end_and_leap_day(tmp_path):
    async def verify():
        hass = await make_hass(tmp_path)
        try:
            with patch(
                "custom_components.apple_dav_connect.async_get_clientsession",
                return_value=DavFixture(),
            ):
                entry = await setup_carddav_entry(hass)
            coordinator = entry.runtime_data.contacts
            platform = next(
                platform
                for platform in entity_platform.async_get_platforms(hass, DOMAIN)
                if platform.domain == "sensor"
            )
            today_id = "sensor.apple_dav_birthdays_today"
            upcoming_id = "sensor.apple_dav_birthdays_upcoming"
            zone = ZoneInfo("Europe/Berlin")
            contacts = (
                Contact("1", "Heute Beispiel", "Heute", (12, 30)),
                Contact("2", "Zora Beispiel", "Zora", (12, 31)),
                Contact("3", "anna Beispiel", "anna", (12, 31)),
                Contact("4", "Mara Beispiel", "Mara", (1, 1), birth_year=2000),
                Contact("5", "Toni Beispiel", "Toni", (1, 9)),
                Contact("6", "Dana Beispiel", "Dana", (1, 10)),
                Contact("7", "Noa Beispiel", "Noa", (2, 29)),
                Contact("8", "Jona Beispiel", "Jona", None),
            )
            with patch.object(
                dt_util, "now", return_value=datetime(2026, 12, 30, tzinfo=zone)
            ):
                coordinator.async_set_updated_data(contacts)

            assert hass.states.get(today_id).attributes["names"] == ["Heute Beispiel"]
            upcoming = hass.states.get(upcoming_id)
            assert upcoming.state == "4"
            assert upcoming.attributes["start_date"] == "2026-12-31"
            assert upcoming.attributes["end_date"] == "2027-01-09"
            assert upcoming.attributes["days"] == [
                {"date": "2026-12-31", "names": ["anna Beispiel", "Zora Beispiel"]},
                {"date": "2027-01-01", "names": ["Mara Beispiel (27 Jahre)"]},
                {"date": "2027-01-09", "names": ["Toni Beispiel"]},
            ]

            midnight = datetime(2026, 12, 31, tzinfo=zone)
            platform.entities[today_id]._midnight(midnight)
            platform.entities[upcoming_id]._midnight(midnight)
            assert hass.states.get(today_id).attributes["names"] == [
                "anna Beispiel",
                "Zora Beispiel",
            ]
            upcoming = hass.states.get(upcoming_id)
            assert upcoming.state == "3"
            assert upcoming.attributes["days"] == [
                {"date": "2027-01-01", "names": ["Mara Beispiel (27 Jahre)"]},
                {"date": "2027-01-09", "names": ["Toni Beispiel"]},
                {"date": "2027-01-10", "names": ["Dana Beispiel"]},
            ]

            platform.entities[upcoming_id]._midnight(datetime(2027, 2, 26, tzinfo=zone))
            assert hass.states.get(upcoming_id).attributes["days"] == []
            platform.entities[upcoming_id]._midnight(datetime(2028, 2, 26, tzinfo=zone))
            assert hass.states.get(upcoming_id).attributes["days"] == [
                {"date": "2028-02-29", "names": ["Noa Beispiel"]},
            ]
        finally:
            await hass.async_stop(force=True)

    asyncio.run(verify())


def test_reminders_are_optional_if_apple_has_no_vtodo_collections(tmp_path):
    async def verify():
        hass = await make_hass(tmp_path)
        fixture = DavFixture()
        fixture.no_tasks = True
        try:
            with patch(
                "custom_components.apple_dav_connect.async_get_clientsession",
                return_value=fixture,
            ):
                manager = hass.config_entries
                form = await manager.flow.async_init(DOMAIN, context={"source": "user"})
                form = await manager.flow.async_configure(
                    form["flow_id"],
                    {
                        "username": "fake@example.invalid",
                        "password": secrets.token_hex(8),
                        CARDDAV_URL: APPLE_CONTACTS,
                        CALDAV_URL: APPLE_CALENDAR,
                    },
                )
                choices = form["data_schema"]({})
                assert choices.get(TASK_LISTS) is None
                assert choices[NATIVE_TODO] == []
                created = await manager.flow.async_configure(form["flow_id"], choices)
                await hass.async_block_till_done(wait_background_tasks=True)
                entry = created["result"]
                assert all(
                    not Collection(**item).accepts("VTODO")
                    for item in entry.data[COLLECTIONS].values()
                )
                assert entry.state is config_entries.ConfigEntryState.LOADED
                assert await manager.async_unload(entry.entry_id)
        finally:
            await hass.async_stop(force=True)

    asyncio.run(verify())


def test_upgrade_enables_full_names_and_age_for_existing_birthdays_sensor(tmp_path):
    async def verify():
        hass = await make_hass(tmp_path)
        fixture = DavFixture()
        fixture.contact_birth_year = 2000
        try:
            with patch(
                "custom_components.apple_dav_connect.async_get_clientsession",
                return_value=fixture,
            ):
                await verify_birthday_upgrade(hass)
        finally:
            await hass.async_stop(force=True)

    asyncio.run(verify())


async def verify_birthday_upgrade(hass):
    manager = hass.config_entries
    registry = entity_registry.async_get(hass)
    with (
        patch.object(AppleDavConfigFlow, "MINOR_VERSION", 1),
        patch.object(BirthdaysToday, "_attr_has_entity_name", False),
    ):
        entry = await setup_carddav_entry(
            hass, **{FIRST_NAME_ONLY: True, CONTACT_INTERVAL: 4}
        )
        assert entry.minor_version == 1
        unique_id = f"{entry.entry_id}_birthdays_today"
        birthday_id = registry.async_get_entity_id("sensor", DOMAIN, unique_id)
        assert hass.states.get(birthday_id).attributes["names"] == ["Alma"]

    assert await manager.async_unload(entry.entry_id)
    contact_unique_id = f"{entry.entry_id}_contacts"
    contact_id = registry.async_get_entity_id("sensor", DOMAIN, contact_unique_id)
    legacy_id = f"sensor.apple_dav_connect_{entry.entry_id.lower()}_contacts"
    saved_contact = registry.async_update_entity(contact_id, new_entity_id=legacy_id)
    dashboard_id = "sensor.familiengeburtstage"
    registry.async_update_entity(birthday_id, new_entity_id=dashboard_id)
    registry.async_remove("sensor.apple_dav_birthdays_upcoming")

    old_data = dict(entry.data)
    old_options = dict(entry.options)
    assert await manager.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.minor_version == 2
    assert entry.data == old_data
    assert entry.options == {**old_options, FIRST_NAME_ONLY: False}
    assert registry.async_get_entity_id("sensor", DOMAIN, unique_id) == dashboard_id
    assert registry.async_get(legacy_id).id == saved_contact.id
    assert hass.states.get(legacy_id).state == "1"
    assert hass.states.get("sensor.apple_dav_birthdays_upcoming").state == "0"
    birthdays = hass.states.get(dashboard_id)
    expected_age = dt_util.now().year - 2000
    assert birthdays.state == "1"
    assert birthdays.attributes["names"] == [f"Alma Beispiel ({expected_age} Jahre)"]
    assert birthdays.attributes["friendly_name"] == "Apple DAV birthdays today"
    assert "names" in birthdays.state_info["unrecorded_attributes"]
    assert await manager.async_unload(entry.entry_id)
