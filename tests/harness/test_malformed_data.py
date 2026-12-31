"""One unexpected item must not take the rest of the account down."""

from typing import Any

import pytest
from homeassistant.config_entries import ConfigEntryState

from tests.harness.cloud import Cloud

AC = "climate.living_room_nature_remo_living_ac"
POWER = "sensor.meter_nature_remo_meter_power"
HALL_TEMPERATURE = "sensor.hall_nature_remo_hall_temperature"

BREAKAGES = [
    pytest.param("appliance-ac", lambda ac: ac.pop("settings"), AC, id="ac-without-settings"),
    pytest.param("appliance-ac", lambda ac: ac["aircon"].pop("range"), AC, id="ac-without-range"),
    pytest.param(
        "appliance-ac",
        lambda ac: ac["aircon"]["range"].update(modes={"unheard-of": {}}),
        AC,
        id="ac-without-a-known-mode",
    ),
    pytest.param("appliance-meter", lambda meter: meter.pop("smart_meter"), POWER, id="meter"),
]


@pytest.mark.parametrize(("appliance_id", "damage", "entity_id"), BREAKAGES)
async def test_malformed_appliance_is_skipped_at_setup(
    hass, cloud: Cloud, caplog, appliance_id: str, damage: Any, entity_id: str
) -> None:
    """The other appliances are set up, and the log names the skipped one."""
    second_ac = {**cloud.appliances["appliance-ac"], "id": "appliance-ac-2", "nickname": "Hall AC"}
    damage(cloud.appliances[appliance_id])
    cloud.appliances["appliance-ac-2"] = (
        second_ac
        if appliance_id != "appliance-ac"
        else {
            **second_ac,
            "settings": {"mode": "cool", "temp": "26", "button": "", "vol": "auto", "dir": "auto"},
            "aircon": {"range": {"modes": {"cool": {"temp": ["26"], "vol": [], "dir": []}}}},
        }
    )

    await cloud.setup()

    assert hass.states.get(entity_id) is None
    assert cloud.state("climate.living_room_nature_remo_hall_ac").state == "cool"
    assert cloud.state(HALL_TEMPERATURE).state == "21.5"
    assert f"Skipping Nature Remo item {appliance_id}" in caplog.text


async def test_appliance_malformed_later_is_unavailable_until_it_recovers(
    cloud: Cloud, caplog
) -> None:
    """A later poll skips only the malformed appliance, and logs it once."""
    await cloud.setup()
    settings = cloud.appliances["appliance-ac"].pop("settings")

    await cloud.poll()
    await cloud.poll()

    assert cloud.state(AC).state == "unavailable"
    assert cloud.state(POWER).state == "450.0"
    assert caplog.text.count("Skipping Nature Remo item appliance-ac") == 1

    cloud.appliances["appliance-ac"]["settings"] = settings
    await cloud.poll()
    assert cloud.state(AC).state == "cool"


async def test_malformed_device_and_item_without_an_id_are_skipped(cloud: Cloud, caplog) -> None:
    """Items that are not even objects do not stop the poll."""
    cloud.devices[0]["newest_events"] = "none"
    cloud.appliances["broken"] = None  # type: ignore[assignment]

    await cloud.setup()

    assert cloud.state(AC).attributes["current_temperature"] is None
    assert cloud.state(HALL_TEMPERATURE).state == "21.5"
    assert "Skipping Nature Remo item device-living" in caplog.text
    assert "Skipping Nature Remo item without an ID" in caplog.text


async def test_unsupported_appliance_type_is_ignored_silently(cloud: Cloud, caplog) -> None:
    """A type that the integration has no platform for is not an error."""
    cloud.appliances["appliance-fan"]["type"] = "SOMETHING_NEW"

    await cloud.setup()

    assert "Skipping" not in caplog.text


async def test_response_that_is_not_a_list_retries_setup(hass, cloud: Cloud) -> None:
    """A response with another shape fails the poll instead of an entity."""
    cloud.devices = {"message": "maintenance"}  # type: ignore[assignment]
    cloud.serve()
    cloud.entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(cloud.entry.entry_id)

    assert cloud.entry.state is ConfigEntryState.SETUP_RETRY


async def test_unknown_mode_is_left_out_and_shown_as_unknown(cloud: Cloud) -> None:
    """The air conditioner stays usable when it reports a mode without an equivalent."""
    air_conditioner = cloud.appliances["appliance-ac"]
    air_conditioner["aircon"]["range"]["modes"]["unheard-of"] = {"temp": ["1"]}
    air_conditioner["settings"]["mode"] = "unheard-of"
    await cloud.setup()

    state = cloud.state(AC)
    assert state.state == "unknown"
    assert state.attributes["hvac_modes"] == ["cool", "off"]

    cloud.respond("/appliances/appliance-ac/aircon_settings", {"mode": "cool", "button": ""})
    await cloud.act("climate.turn_on", AC)
    assert cloud.commands == [
        (
            "/appliances/appliance-ac/aircon_settings",
            {"operation_mode": "cool", "temperature": "28"},
        )
    ]
    assert cloud.state(AC).state == "cool"
