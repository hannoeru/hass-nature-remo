"""Appliances and devices that appear in or leave the account while it is loaded."""

import copy

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.nature_remo.const import DOMAIN
from tests.harness.cloud import Cloud
from tests.harness.payloads import remo_device

ENTITIES = [
    ("appliance-ac", "climate.living_room_nature_remo_living_ac"),
    ("appliance-fan", "switch.living_room_nature_remo_fan"),
    ("appliance-light", "light.living_room_nature_remo_ceiling"),
    ("appliance-tv", "media_player.living_room_nature_remo_tv"),
    ("appliance-meter", "sensor.meter_nature_remo_meter_energy_consumed"),
]


@pytest.mark.parametrize(("appliance_id", "entity_id"), ENTITIES)
async def test_appliance_leaves_and_comes_back(
    hass: HomeAssistant, cloud: Cloud, appliance_id: str, entity_id: str
) -> None:
    """Its entity is removed, and returns with the name that the user gave it."""
    await cloud.setup()
    registry = er.async_get(hass)
    registry.async_update_entity(entity_id, name="My name")
    appliance = cloud.appliances.pop(appliance_id)

    await cloud.poll()
    assert hass.states.get(entity_id) is None
    assert registry.async_get(entity_id) is None

    cloud.appliances[appliance_id] = appliance
    await cloud.poll()
    assert cloud.state(entity_id).state != "unavailable"
    entry = registry.async_get(entity_id)
    assert entry is not None
    assert entry.name == "My name"


async def test_new_appliance_and_device_are_added(cloud: Cloud, caplog) -> None:
    """A poll adds only what is new."""
    await cloud.setup()
    television = copy.deepcopy(cloud.appliances["appliance-tv"])
    cloud.appliances["appliance-tv-2"] = {**television, "id": "appliance-tv-2", "nickname": "TV 2"}
    cloud.devices.append(remo_device("device-attic", "Attic", temperature=30.5))

    await cloud.poll()
    await cloud.poll()

    assert cloud.state("media_player.living_room_nature_remo_tv_2").state == "unknown"
    assert cloud.state("sensor.attic_nature_remo_attic_temperature").state == "30.5"
    assert "does not generate unique IDs" not in caplog.text


async def test_new_reading_is_added(cloud: Cloud) -> None:
    """A meter can start to report returned energy after solar panels are installed."""
    await cloud.setup()
    cloud.appliances["appliance-meter"]["smart_meter"]["echonetlite_properties"].append(
        {"epc": 227, "val": 5}
    )

    await cloud.poll()

    assert cloud.state("sensor.meter_nature_remo_meter_energy_returned").state == "5.0"


async def test_device_that_left_is_removed(hass: HomeAssistant, cloud: Cloud) -> None:
    await cloud.setup()
    registry = dr.async_get(hass)
    hall = (DOMAIN, "device-hall")
    assert registry.async_get_device_by_identifier(hall, cloud.entry.entry_id)
    del cloud.devices[1]

    await cloud.poll()

    assert registry.async_get_device_by_identifier(hall, cloud.entry.entry_id) is None
    assert hass.states.get("sensor.hall_nature_remo_hall_temperature") is None
    assert cloud.state("sensor.living_room_nature_remo_living_room_temperature").state == "24.0"


async def test_device_that_an_appliance_still_uses_is_kept(
    hass: HomeAssistant, cloud: Cloud
) -> None:
    """Removing it would remove the entities of the appliance too."""
    await cloud.setup()
    del cloud.devices[0]

    await cloud.poll()

    state = cloud.state("climate.living_room_nature_remo_living_ac")
    assert state.state == "cool"
    assert state.attributes["current_temperature"] is None


async def test_appliance_that_left_while_unloaded_is_removed(
    hass: HomeAssistant, cloud: Cloud
) -> None:
    await cloud.setup()
    del cloud.appliances["appliance-tv"]
    cloud.serve()

    await hass.config_entries.async_reload(cloud.entry.entry_id)
    await hass.async_block_till_done()

    assert er.async_get(hass).async_get("media_player.living_room_nature_remo_tv") is None


async def test_malformed_appliance_is_not_removed(hass: HomeAssistant, cloud: Cloud) -> None:
    """The appliance is still in the account, so its entity only becomes unavailable."""
    await cloud.setup()
    del cloud.appliances["appliance-tv"]["tv"]

    await cloud.poll()

    assert cloud.state("media_player.living_room_nature_remo_tv").state == "unavailable"


async def test_nothing_is_removed_while_an_item_has_no_id(
    hass: HomeAssistant, cloud: Cloud
) -> None:
    """The item without an ID can be the one that is missing."""
    await cloud.setup()
    del cloud.appliances["appliance-tv"]["id"]

    await cloud.poll()

    assert cloud.state("media_player.living_room_nature_remo_tv").state == "unavailable"
